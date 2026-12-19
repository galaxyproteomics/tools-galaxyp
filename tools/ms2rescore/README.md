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
through Galaxy's `ms2pip_models` tool data table. Install bundles with the
**MS2PIP models** data manager
(`data_managers/data_manager_ms2pip_models`): it downloads the models for the
ms2pip release installed alongside it, verifies every file against the SHA-1
digests compiled into that release, and registers one bundle per model name.
Select the bundle in the tool form, or deselect the MS2PIP feature generator
(the bundle input is optional for that case).

The wrappers only offer data-table bundles whose `version` column matches the
ms2pip series they pin, so bundles and requirement cannot drift apart. MS2PIP
validates the model files against digests compiled into its release; if ms2pip
is upgraded, re-run the data manager so the bundle matches the new release.

`ms2rescore` links bundle files into the job directory rather than copying them,
because a bundle can be close to a gigabyte. `ms2rescore_idxml` passes the
bundle path directly; keep the bundle directory complete, readable, and
preferably read-only so jobs cannot modify it. The bundle does not supply DeepLC
models; DeepLC ships its weights in the wheel, so no provisioning is needed for
it.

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
