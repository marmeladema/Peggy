import functools
import warnings
from importlib import resources
from json import loads as json_loads

import peggy
from peggy.analysis import AmbiguityWarning, ambiguous_rules
from .json import grammar2json as json_grammar2json
from .pegjs import grammar2json as pegjs_grammar2json
from .waxeye import grammar2json as waxeye_grammar2json


def read(name):
	return resources.files(__name__).joinpath(name).read_text('utf-8')


all = {
    'json': {
        'source': read('json.json'),
        'tree': json_loads(read('json.json')),
        'rule': 'Json',
        'convert': json_grammar2json,
    },
    'pegjs': {
        'source': read('pegjs.pegjs'),
        'tree': json_loads(read('pegjs.json')),
        'rule': 'Grammar',
        'convert': pegjs_grammar2json,
    },
    'waxeye': {
        'source': read('waxeye.peg'),
        'tree': json_loads(read('waxeye.json')),
        'rule': 'Grammar',
        'convert': waxeye_grammar2json,
    },
}


@functools.cache
def load(grammar, debug = False):
	"""
	Parser of a grammar format.
	"""
	return peggy.Peggy(all[grammar]['tree'], debug = debug)


def parse(grammar, data, debug = False):
	return load(grammar, debug).parse(data, all[grammar]['rule'])


def convert(grammar, data, ast):
	parser = peggy.Peggy(all[grammar]['convert'](ast.nodes[0], data))
	parser.compute_lookahead()
	for name in ambiguous_rules(parser._grammar):
		warnings.warn(
		    'Rule {} can call itself at both ends: operators are grouped to '
		    'the right, whatever their precedence is. Use one rule per level '
		    'of precedence instead.'.format(name),
		    AmbiguityWarning,
		    stacklevel = 2
		)
	return parser
