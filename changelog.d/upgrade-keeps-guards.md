- `chock install --selection` over a plugin that chock 1.4 built keeps that plugin's guards on unless they were
  switched off. Every session start says so, and `chock bundle on --keep-current --scope user|repo` writes what
  is on and moves it to the new rules. A plugin removed before rebuilding, a second machine, a teammate building
  fresh and a build by another route start with every guard off.
