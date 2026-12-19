# MS2Rescore tools

This directory hosts two wrappers that are deployed as two separate ToolShed
repositories (see `.shed.yml`):

- **ms2rescore** (`ms2rescore.xml`): wraps the current MS2Rescore 4 release. It
  reads PSM files in several formats, adds predicted fragmentation intensity
  (MS2PIP), retention time (DeepLC), spectrum annotation and basic features,
  rescores with Ristretto/mokapot, and writes tabular results.
- **ms2rescore_idxml** (`ms2rescore_idxml.xml`): wraps MS2Rescore 3.1.5, the
  last release with idXML support, through the `ms2rescore_cli.py` adapter of
  nf-core/mhcquant. It adds the same rescoring features to OpenMS idXML files
  and writes them back as idXML, so OpenMS workflows can feed them to
  PSMFeatureExtractor and PercolatorAdapter.

MS2Rescore 4 dropped idXML support, so the two wrappers pin different
requirement versions; see the comment on the `requirements` in `macros.xml`
and the requirement comments in each wrapper.

The adapter `ms2rescore_cli.py` is vendored from nf-core/mhcquant (MIT license,
(c) Jonas Scheid); see its header for the exact upstream revision and the local
changes. Both wrappers declare Apache-2.0, matching the upstream MS2Rescore
license; the repository itself is licensed under the MIT `LICENSE` at its root.

# MS2PIP model bundles

Both tools need an administrator-provisioned MS2PIP model bundle, provided
through Galaxy's `ms2pip_models` tool data table. There is no download fallback
in the wrappers: select the MS2PIP model bundle in the tool form, or deselect
the MS2PIP feature generator (the bundle input is optional for that case).

Provision bundles with the **MS2PIP models** data manager
(`data_managers/data_manager_ms2pip_models`). It downloads the models for the
ms2pip release installed alongside it, verifies every file against the SHA-1
digests compiled into that release, and registers one bundle per model name. The
wrappers only offer bundles whose `version` column matches the ms2pip series
they pin (`@MS2PIP_VERSION@`), so the two cannot drift apart.

Bundles can also be registered by hand. Add a tab-separated row to the table's
`ms2pip_models.loc` with all seven columns. For example (columns are separated
by tabs):

```text
ms2pip_4.2.0_HCD2021	MS2PIP HCD2021 (ms2pip 4.2.0)	4.2.0	HCD2021	model_20210416_HCD2021_B.xgboost,model_20210416_HCD2021_Y.xgboost	c086c599f618b199bbb36e2411701fb2866b24c8,22a5a137e29e69fa6d4320ed7d701b61cbdc4fcf	/srv/galaxy/data/ms2pip/ms2pip_4.2.0_HCD2021
```

The columns are: stable bundle ID, display name, the ms2pip release that validated
the files (`4.2`, or `4.2.0` for a three-component pin), the model name the bundle
satisfies, the model file names, their SHA-1 digests in the same order, and an
absolute directory path. The tools read `models` and `path`; `files` and `sha1`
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

The wrappers link the bundle files into the job directory rather than copying
them, because a bundle can be close to a gigabyte and the copy would be paid per
job on any filesystem without reflink support.

This makes one assumption, which the data manager enforces: **a bundle directory
holds exactly the files that were installed, and nothing edits it afterwards.**
MS2PIP repairs a model whose SHA-1 does not match the digests compiled into the
installed ms2pip, using `urllib.request.urlretrieve(..., os.path.join(model_dir,
name))`, which is `open(name, 'wb')` and therefore follows a symlink and truncates
its target. A mismatch would rewrite the administrator's file. The data manager
checks those same digests at install time, and the tools only offer bundles
recorded for the ms2pip release they pin, so the repair path is not reachable.
A *missing* model file is harmless either way: no link is created for it, so the
repair writes a real file into the job directory.

Do not edit, prune or hand-assemble a bundle directory. If a model file ever does
fail validation, fix the bundle with the data manager rather than working around
it here: on a linked bundle a mismatch corrupts the shared copy rather than just
the job.

Use a distinct stable bundle ID when the model set or dependency version changes.
The bundle does not supply DeepLC models; DeepLC ships its weights in the wheel, so
no provisioning is needed for it.

# Tests

The CI tests run without any model bundle: they deselect the MS2PIP feature
generator and use `test-data/model-bundle`, which only contains `fixture.txt`
and exercises the data table wiring, not MS2PIP. The tests that do exercise
MS2PIP are commented out in both wrappers and require a real model bundle
registered in `test-data/ms2pip_models.loc`; see the comment above them in each
file.

Notes:

- The `ms2rescore` wrapper's tests were validated against a genuine HCD2021
  bundle (15 of 15 passing locally); the MS2PIP tests are commented out because
  the model files (about 955 MB upstream) cannot be committed.
- The `ms2rescore_idxml` wrapper's tests exercise the **basic** generators and
  DeepLC on a small merged fixture. MS2PIP was verified locally on the same
  fixtures with the Immuno-HCD bundle, but its model files are too large for
  CI; ms2rescore's own spectrum-file resolution (only exercised by MS2PIP) is
  therefore not covered by the CI tests.
