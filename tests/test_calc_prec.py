import json
import os
import unittest

import peggy
from . import util

peg_path = os.path.join(os.path.dirname(__file__), 'grammars', 'calc_prec.peg')
json_path = os.path.join(
    os.path.dirname(__file__), 'grammars', 'calc_prec.json'
)

with open(json_path) as json_fd:
	grammar = json.load(json_fd)


def group(ast, data):
	"""
	Write back an expression with parentheses around each operation.
	"""
	children = [group(child, data) for child in ast['children']]
	if not children:
		return peggy.astdata(ast, data)
	if ast['step']['data'] == 'Power' and len(children) == 2:
		children.insert(1, '^')
	if len(children) == 1:
		return children[0]
	return '({})'.format(''.join(children))


class TestCalcPrec(util.PeggyTestCase):
	def test_idempotence(self):
		with open(peg_path) as peg_fd:
			return self.idempotence('waxeye', peg_fd.read(), grammar)

	def test_grouping(self):
		for data, expected in (
		    ('12', '12'),
		    ('1-2-3', '((1-2)-3)'),
		    ('8/4/2', '((8/4)/2)'),
		    ('1+2*3', '(1+(2*3))'),
		    ('1*2+3', '((1*2)+3)'),
		    ('1-2*3-4', '((1-(2*3))-4)'),
		    ('2^3^2', '(2^(3^2))'),
		    ('2*3^2*4', '((2*(3^2))*4)'),
		    ('1-(2-3)', '(1-(2-3))'),
		    ('(1+2)*3', '((1+2)*3)'),
		):
			with self.subTest(data = data):
				ast = peggy.Peggy(grammar).parse(data, 'Sum')
				self.assertFalse(ast['error'])
				self.assertEqual(ast['length'], len(data))
				self.assertEqual(group(ast['nodes'][0], data), expected)


if __name__ == '__main__':
	unittest.main()
