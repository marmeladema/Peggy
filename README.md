Peggy
=====

Peggy is an experimental toolkit for Parsing Expression Grammars (PEGs),
written in Python.

A grammar is first converted to a JSON description, which is then interpreted
by a stack-based state machine to parse some input and build an AST.

Features
--------
* Reads grammars written in [Waxeye](https://waxeye.org/) or
  [PEG.js](https://pegjs.org/) syntax (partial support for both)
* AST generation
* Left-recursive rules, with one rule per level of operator precedence

Peggy does not generate standalone parsers: the Python and C code generators
were removed in 2019 when the engine was rewritten.

Installation
------------
Python 3.11 or later is required. From a checkout:

    $ python3 -m venv .venv
    $ .venv/bin/pip install -e .

Running
-------
Convert a grammar to its JSON description, then parse a file starting from
one of its rules:

    $ .venv/bin/peggyconv waxeye tests/grammars/calc.peg calc.json
    $ echo -n '1+2*3' > input.txt
    $ .venv/bin/peggyparse calc.json Expr input.txt

`python -m peggy.convert` and `python -m peggy` are equivalent. Without an
input file, `peggyparse` reads standard input. Its exit status is 0 only if the
whole input was parsed.

Testing
-------
    $ .venv/bin/python -m unittest

License
-------
All files are under the permissive MIT license.
