# MS2PIP model bundles

MS2Rescore needs an administrator-provisioned MS2PIP model bundle, provided through
Galaxy's `ms2pip_models` tool data table. There is no download fallback in the
wrapper: select the MS2PIP model bundle in the tool form, or deselect the MS2PIP
feature generator.

Add a tab-separated row containing a
stable bundle ID, a display name, a bundle version, and an absolute directory
path to the table's `ms2pip_models.loc` file. For example (columns are separated
by tabs):

```text
ms2pip-4.0.2-hcd-1	MS2PIP HCD bundle	1	/srv/galaxy/models/ms2pip-4.0.2-hcd-1
```

Populate the directory using the same MS2PIP dependency as the installed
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
The bundle does not supply DeepLC models. Manual administration is supported; no
data manager is supplied.

## Tests

The tests in `ms2rescore.xml` run without any model bundle: they deselect the
MS2PIP feature generator and use `test-data/model-bundle`, which only contains
`fixture.txt` and exercises the data table wiring, not MS2PIP. The tests that do
exercise MS2PIP are commented out in the same file and require a real HCD2021
bundle registered in `test-data/ms2pip_models.loc`; see the comment above them.
