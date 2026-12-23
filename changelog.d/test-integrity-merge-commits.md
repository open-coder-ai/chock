- `test_integrity` no longer refuses a merge of the default branch over the test removals it brings in. A test file is
  set aside when this branch did not touch it, or when the commit holds git's own clean three-way result, and
  `origin/main` (else `origin/master`) holds the other parent and that version. In a file still judged, a line that
  parent itself removed is not counted as lost. Anything else, a removal made while resolving included, is judged.
