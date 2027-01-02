import json
import sys
from importlib import resources

import jsonschema

from .analysis import (
    SharedRules, first_chars, first_chars_of_rules, mutually_recursive_rules,
    retried_rules
)
from .chars import Range
from .engine import FAILED, build, run
from .nodes import compile_grammar
from .tree import Result, Tree, astdata, astprint

grammar_schema = json.loads(
    resources.files(__name__).joinpath('grammar.json').read_text('utf-8')
)


class Peggy:
	def __init__(self, grammar, debug = False):

		jsonschema.validate(grammar, grammar_schema)

		self._grammar = grammar
		self._debug = debug
		# typed version of the grammar, created when it is first needed
		self._rules = None

		self.check_rules()
		self._recursive = mutually_recursive_rules(grammar)
		self._retried = retried_rules(grammar)
		analysis = SharedRules(grammar)
		self._shared = analysis.found & self._retried
		self._kept = analysis.kept

	def check_rules(self):
		"""
		Check that all the rules which are called do exist.
		"""
		undefined = set()

		def check(node):
			if node['type'] == 'CALL' and node['data'] not in self._grammar:
				undefined.add(node['data'])

		self.walk(check)
		if undefined:
			raise ValueError(
			    'Undefined rules: {}'.format(', '.join(sorted(undefined)))
			)

	def json(self, *args, **kwargs):
		return json.dumps(self._grammar, *args, **kwargs)

	def walk_node(self, node, func):
		if node['type'] == 'RULE':
			self.walk_node(node['data'], func)
		elif node['type'] == 'SEQUENCE':
			for child in node['data']:
				self.walk_node(child, func)
		elif node['type'] == 'CHOICE':
			for child in node['data']:
				self.walk_node(child, func)
		elif node['type'] == 'RANGE':
			pass
		elif node['type'] == 'STRING':
			pass
		elif node['type'] == 'STRINGI':
			pass
		elif node['type'] == 'CALL':
			pass
		elif node['type'] == 'WILDCARD':
			pass
		else:
			raise RuntimeError('Invalid node type {}'.format(node['type']))
		func(node)

	def walk(self, func):
		for name, rule in self._grammar.items():
			self.walk_node(rule, func)

	def compute_lookahead(self):
		"""
		Compute the characters which can start a match of each node.

		The lookahead is only an optimization: a node whose lookahead does not
		contain the next character must be unable to succeed. Nodes for which
		nothing can be ruled out do not have any.
		"""
		rules = first_chars_of_rules(self._grammar)

		def compute(node):
			predicate = node.get('predicate', None)
			nullable, first = first_chars(
			    {key: node[key] for key in node if key != 'predicate'}, rules
			)
			if nullable or predicate is False or first in (
			    [], [0, sys.maxunicode]
			):
				node.pop('lookahead', None)
			else:
				node['lookahead'] = first

		self.walk(compute)
		self._rules = None

	def parse(self, input, name):
		"""
		Match a rule at the start of the input, and return a Result.
		"""
		if name not in self._grammar:
			raise ValueError('Undefined rule: {}'.format(name))
		if self._rules is None:
			self._rules = compile_grammar(
			    self._grammar, self._recursive, self._retried, self._shared, self._kept
			)
		rule = self._rules[name]
		end, trees, furthest, count = run(self._rules, rule, input, self._debug)
		if end == FAILED:
			return Result(True, 0, (), furthest, count)
		nodes = build(rule.mode, name, 0, end, trees)
		return Result(False, end, nodes, furthest, count)
