import argparse
import json
import pprint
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
	if args.debug:
		pprint.pprint(ast)
	if ast['error'] is False:
		print('Took {} iteration'.format(pparser._count))
		# there is none if the rule does not create nodes
		for node in ast['nodes']:
			peggy.astprint(node, data)
		if ast['length'] < len(data):
			print(
			    'Could only parse {} of {} characters of the input'.format(
			        ast['length'], len(data)
			    ),
			    file = sys.stderr
			)
			return 1
		return 0
	else:
		pprint.pprint(ast)
		pprint.pprint(pparser._error)
		print('Could not parse the input', file = sys.stderr)
		return 1


if __name__ == '__main__':
	sys.exit(main())
