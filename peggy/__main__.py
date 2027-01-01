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
		if len(data) != ast['nodes'][0]['length']:
			print(len(data), '!=', ast['nodes'][0]['length'])
		peggy.astprint(ast['nodes'][0], data)
	else:
		pprint.pprint(ast)
		pprint.pprint(pparser._error)


if __name__ == '__main__':
	main()
