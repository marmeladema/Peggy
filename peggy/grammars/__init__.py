from importlib import resources
from json import loads as json_loads

import peggy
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


def parse(grammar, data, debug = False):
	parser = peggy.Peggy(all[grammar]['tree'], debug = debug)
	ast = parser.parse(data, all[grammar]['rule'])
	return ast


def convert(grammar, data, ast):
	parser = peggy.Peggy(all[grammar]['convert'](ast['nodes'][0], data))
	parser.compute_lookahead()
	return parser
