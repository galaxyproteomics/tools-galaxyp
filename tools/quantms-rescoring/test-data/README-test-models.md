# Running the model-dependent tool tests locally

`quantmsrescoring_msrescore2feature` and `quantmsrescoring_transfer_learning` consume
the model entries the two data managers create (`ms2pip_4.2.0_TMT`,
`alphapeptdeep_v3_generic_1.4.1`). The repository has no test copies of those
tables, so a run needs the models installed. Without a Galaxy admin UI, run the
data managers' own installers; they write the bundles and report the row they would
add to the table.

    D=/tmp/modeldata
    mkdir -p "$D/tool-data"

    # MS2PIP TMT, 6.5 MB. The installer takes the digests from the ms2pip package,
    # so ms2pip 4.2.0 has to be importable; pass --ms2pip-version 4.2.0 when it is
    # not (the flag is only used for the record).
    #
    # One row is written per installed model, and the value embeds the model and the
    # ms2pip version: --model TMT gives ms2pip_4.2.0_TMT, --model TTOF5600 gives
    # ms2pip_4.2.0_TTOF5600 (which is what the data manager's own tests install).
    # The tests select ms2pip_4.2.0_TMT, so TMT has to be among the models, and a
    # different ms2pip patch release changes the value they expect.
    python3 data_managers/data_manager_ms2pip_models/data_manager/ms2pip_models_install.py \
        --model TMT --ms2pip-version 4.2.0 --install-dir "$D/tool-data/ms2pip" \
        --out "$D/ms2pip.json"

    # AlphaPeptDeep v3, 28.7 MB, standard library only.
    python3 data_managers/data_manager_alphapeptdeep_models/data_manager/alphapeptdeep_models_install.py \
        --peptdeep-version 1.4.1 --install-dir "$D/tool-data/alphapeptdeep/alphapeptdeep_v3_generic_1.4.1" \
        --out "$D/apt.json"

Both JSON files hold one entry per installed bundle. Their `path` is recorded the
way each data manager's `data_manager_conf.xml` expects it, and the two differ:

* MS2PIP writes it **relative** to `--install-dir` (the data manager resolves it
  against the output's extra files), so the bundle is `--install-dir/<path>`;
* AlphaPeptDeep writes the **absolute** bundle directory, which is what its data
  manager moves.

Both data managers then put the bundle at
`${GALAXY_DATA_MANAGER_DATA_PATH}/<table>/<value>`, so either move it there or write
that absolute path into the table. Turn the JSON into the data tables with each
table's column order:

    python3 - <<'PY'
    import json, pathlib
    D = pathlib.Path("/tmp/modeldata")
    TABLES = {
        "ms2pip_models": (D / "ms2pip.json",
                          ("value", "name", "version", "models", "files", "sha1", "path"),
                          D / "tool-data" / "ms2pip"),
        "alphapeptdeep_models": (D / "apt.json",
                                 ("value", "name", "model_version", "peptdeep_version",
                                  "files", "sha256", "url", "path"),
                                 None),
    }
    for table, (source, columns, install_dir) in TABLES.items():
        rows = json.loads(source.read_text())["data_tables"][table]
        for row in rows:
            if install_dir is not None:
                row["path"] = str((install_dir / row["path"]).resolve())
        (D / "tool-data" / f"{table}.loc").write_text(
            "".join("\t".join(str(row[column]) for column in columns) + "\n" for row in rows))
    PY

and declare the tables in a `tool_data_table_conf.xml`. The `<file path>` must be
**absolute**: Galaxy resolves a relative one against the Galaxy root, not against
the data path, so a relative path silently yields empty tables.

    <tables>
        <table name="ms2pip_models" comment_char="#">
            <columns>value, name, version, models, files, sha1, path</columns>
            <file path="/tmp/modeldata/tool-data/ms2pip_models.loc"/>
        </table>
        <table name="alphapeptdeep_models" comment_char="#">
            <columns>value, name, model_version, peptdeep_version, files, sha256, url, path</columns>
            <file path="/tmp/modeldata/tool-data/alphapeptdeep_models.loc"/>
        </table>
    </tables>

Then run the tests against that configuration:

    planemo test --tool_data_table /tmp/modeldata/tool_data_table_conf.xml \
        tools/quantms-rescoring/quantmsrescoring_msrescore2feature.xml

A working run renders `stage-models models --ms2pip
'/tmp/modeldata/tool-data/ms2pip/TMT' --alphapeptdeep
'/tmp/modeldata/tool-data/alphapeptdeep/alphapeptdeep_v3_generic_1.4.1'`, i.e. the
tool consumes exactly the bundles the data managers installed.

CI needs the same two installers run before this repository's test chunk, otherwise
the tools have no bundles to select.
