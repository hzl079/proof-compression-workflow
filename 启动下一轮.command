#!/bin/zsh
set -eu
cd "${0:A:h}"
date +%Y%m%d-%H%M%S > .current-round
exec ./运行或续跑.command
