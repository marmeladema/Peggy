import argparse
import json
import sys
from pathlib import Path

import peggy

parser = argparse.ArgumentParser(
    description = 'Parse some input according to a Parsing Expression Grammar.'
)
parser.add_argument('grammar', type = Path)
parser.add_argument('rule')
parser.add_argument('input', type = Path, nargs = '?')
parser.add_argument('-d', '--debug', default = False, action = 'store_true')


def main(cmdline = None):
	args = parser.parse_args(cmdline)

	grammar = json.loads(args.grammar.read_text('utf-8'))
	if args.input is None:
		data = sys.stdin.read()
	else:
		data = args.input.read_text('utf-8')

	pparser = peggy.Peggy(grammar, debug = args.debug)
	ast = pparser.parse(data, args.rule)
	if not ast.error:
		print('Took {} iteration'.format(ast.count))
		# there is none if the rule does not create nodes
		for node in ast.nodes:
			peggy.astprint(node, data)
		if ast.length == len(data):
			return 0
		message = 'Could only parse {} of {} characters of the input'.format(
		    ast.length, len(data)
		)
	else:
		message = 'Could not parse the input'
	line = data.count('\n', 0, ast.furthest) + 1
	column = ast.furthest - data.rfind('\n', 0, ast.furthest)
	print(
	    '{}: error at line {}, column {}'.format(message, line, column),
	    file = sys.stderr
	)
	return 1


if __name__ == '__main__':
	sys.exit(main())
