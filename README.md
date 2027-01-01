Peggy
=====

Peggy is an experimental toolkit for Parsing Expression Grammars (PEGs),
written in Python.

A grammar is first converted to a JSON description, which is then interpreted
by a stack-based state machine to parse some input and build an AST.

Features
--------
* Reads grammars written in [Waxeye](https://waxeye.org/) or
  [PEG.js](https://pegjs.org/) syntax (partial support for both: labels, actions
  and code blocks are not supported)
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

The same from Python:

    import json
    import peggy

    with open('calc.json') as fd:
        parser = peggy.Peggy(json.load(fd))
    data = '1+2*3'
    result = parser.parse(data, 'Expr')
    if result.error or result.length < len(data):
        print('Error at position', result.furthest)
    else:
        peggy.astprint(result.nodes[0], data)

Nodes of the tree have a `rule`, a `start`, an `end` and `children`.

Tree nodes
----------
In Waxeye grammars, the arrow of a rule tells which nodes it creates:

* `A <- ...` always creates a node
* `A <= ...` creates a node, unless it would have exactly one child, which then
  takes its place
* `A <: ...` never creates any node, nor do the rules it calls

Only rules create nodes: the text matched by literals and character classes is not
a child. With `A <= '-' B | B`, both `-1` and `1` give the node of `B`. Use a rule
for the sign, such as `Minus <- '-'`, to tell them apart.

Operator precedence
-------------------
Use one rule per level of precedence, from the loosest to the tightest. Recurse
on the left for operators which are grouped to the left, and on the right for the
others:

    Sum     <- Sum [+\-] Product | Product
    Product <- Product [*/] Power | Power
    Power   <- Value '^' Power | Value
    Value   <- '(' Sum ')' | +[0-9]

`1-2-3*4` is then parsed as `(1-2)-(3*4)`, and `2^3^2` as `2^(3^2)`. See
`tests/grammars/calc_prec.peg` for a complete example.

Avoid rules which call themselves at both ends, such as `S <- S '-' S | N`: they do
not tell how to group operators, and Peggy always groups them to the right.
`peggyconv` warns about them.

Testing
-------
    $ .venv/bin/python -m unittest

License
-------
All files are under the permissive MIT license.
