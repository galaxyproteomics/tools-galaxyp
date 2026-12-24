# MS2PIP model bundles

The wrapper can also run feature generation only and write the rescoring features
back into a single input idXML file for OpenMS PSMFeatureExtractor and
PercolatorAdapter; the feature names output lists the feature columns.

MS2Rescore needs an administrator-provisioned MS2PIP model bundle, provided through
Galaxy's `ms2pip_models` tool data table. There is no download fallback in the
wrapper: select the MS2PIP model bundle in the tool form, or deselect the MS2PIP
feature generator.

Provision bundles with the **MS2PIP models** data manager
(`data_managers/data_manager_ms2pip_models`). It downloads the models for the
ms2pip release installed alongside it, verifies every file against the SHA-1
digests compiled into that release, and registers one bundle per model name. The
wrapper only offers bundles whose `version` column matches the ms2pip series it
pins (`@MS2PIP_VERSION@`), so the two cannot drift apart.

Bundles can also be registered by hand. Add a tab-separated row to the table's
`ms2pip_models.loc` with all seven columns. For example (columns are separated
by tabs):

```text
ms2pip_4.2.0_HCD2021	MS2PIP HCD2021 (ms2pip 4.2.0)	4.2.0	HCD2021	model_20210416_HCD2021_B.xgboost,model_20210416_HCD2021_Y.xgboost	c086c599f618b199bbb36e2411701fb2866b24c8,22a5a137e29e69fa6d4320ed7d701b61cbdc4fcf	/srv/galaxy/data/ms2pip/ms2pip_4.2.0_HCD2021
```

The columns are: stable bundle ID, display name, the ms2pip release that validated
the files (`4.2`, or `4.2.0` for a three-component pin), the model name the bundle
satisfies, the model file names, their SHA-1 digests in the same order, and an
absolute directory path. The tool reads `models` and `path`; `files` and `sha1`
make the row auditable.

To build a bundle by hand, use the same ms2pip dependency as the installed
MS2Rescore environment. For example, inside that environment:

```sh
python -c "from ms2pip._utils.xgb_models import validate_model; validate_model('HCD', '/path/to/bundle')"
```

Repeat for each supported model to be made available. MS2PIP checks each model
file against its published SHA-1 hash and downloads missing or invalid files into
the job directory during a job, never into the shared bundle. Provide all files
required by the model for offline use: a deliberate modification of a model file
(for example a pruned model for testing) does not pass the hash check and will be
replaced by a download.

The wrapper links the bundle files into the job directory rather than copying them,
because a bundle can be close to a gigabyte and the copy would be paid per job on
any filesystem without reflink support.

This makes one assumption, which the data manager enforces: **a bundle directory
holds exactly the files that were installed, and nothing edits it afterwards.**
MS2PIP repairs a model whose SHA-1 does not match the digests compiled into the
installed ms2pip, using `urllib.request.urlretrieve(..., os.path.join(model_dir,
name))`, which is `open(name, 'wb')` and therefore follows a symlink and truncates
its target. A mismatch would rewrite the administrator's file. The data manager
checks those same digests at install time, and the tool only offers bundles
recorded for the ms2pip release it pins, so the repair path is not reachable.
A *missing* model file is harmless either way: no link is created for it, so the
repair writes a real file into the job directory.

Do not edit, prune or hand-assemble a bundle directory. If a model file ever does
fail validation, fix the bundle with the data manager rather than working around
it here: on a linked bundle a mismatch corrupts the shared copy rather than just
the job.

Use a distinct stable bundle ID when the model set or dependency version changes.
The bundle does not supply DeepLC models; DeepLC ships its weights in the wheel, so
no provisioning is needed for it.

## Tests

The tests in `ms2rescore.xml` run without any model bundle: they deselect the
MS2PIP feature generator and use `test-data/model-bundle`, which only contains
`fixture.txt` and exercises the data table wiring, not MS2PIP. The tests that do
exercise MS2PIP are commented out in the same file and require a real HCD2021
bundle registered in `test-data/ms2pip_models.loc`; see the comment above them.
