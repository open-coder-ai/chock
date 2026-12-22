- `test_integrity` no longer refuses a merge of the default branch over the test removals it brings in. A test file is
  set aside only when this branch did not touch it, the commit takes the other parent's version, and `origin/main` or
  `origin/master` holds that parent and that version. Anything else, a removal made while resolving included, is judged.
