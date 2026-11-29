# MS2PIP model bundles

MS2Rescore can use an administrator-provisioned MS2PIP model bundle through
Galaxy's `ms2pip_models` tool data table. Add a tab-separated row containing a
stable bundle ID, a display name, and an absolute directory path to the table's
`ms2pip_models.loc` file. The directory must be readable on the job worker and
inside the container. All files should be directly in that directory.

Populate the directory using the same MS2PIP dependency as the installed
MS2Rescore environment. For example, inside that environment:

```sh
python -c "from ms2pip._utils.xgb_models import validate_model; validate_model('HCD', '/path/to/bundle')"
```

Repeat for each supported model to be made available. MS2PIP downloads missing
files and checks them against its published model hashes. Use a distinct stable
bundle ID when the model set or dependency version changes. The wrapper copies
the bundle to the job's working directory; it never writes to the shared copy.
MS2PIP will download any missing or invalid files during a job, so provide all
files required by the model for offline use. The bundle does not supply DeepLC
models. Manual administration is supported; no data manager is supplied.
