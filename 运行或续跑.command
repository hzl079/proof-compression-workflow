#!/bin/zsh
set -eu
cd "${0:A:h}"
if [[ $# == 0 && -f .current-round ]]; then
    python3 -B run.py --round "$(<.current-round)" --focus '优先未覆盖的证明。寻找可共享的中间结论、等价变换、直接估计和减少分类讨论的新构造'
else
    python3 -B run.py "$@"
fi
