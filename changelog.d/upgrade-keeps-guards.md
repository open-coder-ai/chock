- `chock install --selection` over a plugin that chock 1.4 built keeps that plugin's guards on unless they were
  switched off. Every session start says so, and `chock bundle on --keep-current` writes them on in your own file
  and moves the plugin to the new rules. A plugin removed before rebuilding, a second machine, a teammate building
  fresh and a build by another route start with every guard off.
