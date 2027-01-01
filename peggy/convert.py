import argparse
import sys
import warnings
from pathlib import Path

import peggy
import peggy.grammars

parser = argparse.ArgumentParser(description = 'Peggy grammar converter')
parser.add_argument(
    'input',
    type = str,
    choices = peggy.grammars.all.keys(),
    help = 'Grammar input format'
)
parser.add_argument('grammar', type = Path, help = 'Grammar input file')
parser.add_argument(
    'output',
    type = Path,
    nargs = '?',
    help = 'JSON output file (default: standard output)'
)
parser.add_argument('-d', '--debug', action = 'store_true', default = False)


def main(cmdline = None):
	args = parser.parse_args(cmdline)

	data = args.grammar.read_text('utf-8')

	ast = peggy.grammars.parse(args.input, data, debug = args.debug)

	if ast['error'] is True:
		raise RuntimeError(
		    'Could not parse input grammar with {} format'.format(args.input)
		)
	elif ast['length'] < len(data):
		raise RuntimeError(
		    'Could only parse {} of {} bytes of input grammar with {} format'.
		    format(ast['length'], len(data), args.input)
		)
	if args.debug:
		peggy.astprint(ast['nodes'][0], data)

	with warnings.catch_warnings(record = True) as caught:
		warnings.simplefilter('always')
		pparser = peggy.grammars.convert(args.input, data, ast)
	for warning in caught:
		print('Warning: {}'.format(warning.message), file = sys.stderr)
	output = pparser.json(indent = 2, sort_keys = True) + '\n'
	if args.output is None:
		sys.stdout.write(output)
	else:
		args.output.write_text(output, 'utf-8')


if __name__ == '__main__':
	main()
