# Third-party notices

This repository licenses only the compatibility-layer source under MIT.

The local release builder can copy an existing Python runtime, PyQt5 modules,
and extracted application payload from `RuntimeRoot`. Those files are not
relicensed by this repository and retain their respective upstream licenses.

The source repository intentionally excludes those large runtime files. Upload
the generated ZIP as a GitHub **Release asset**, rather than committing it to
Git history.
