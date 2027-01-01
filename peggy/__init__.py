import sys
import pprint
import json
from importlib import resources

import jsonschema

from .analysis import (
    first_chars, first_chars_of_rules, mutually_recursive_rules, retried_rules
)
from .chars import Range

grammar_schema = json.loads(
    resources.files(__name__).joinpath('grammar.json').read_text('utf-8')
)

ast_priority = {
    'BUILD': 0,
    'PRUNE': 1,
    'SKIP': 2,
    'VOID': 3,
}


def prune(nodes):
	"""
	Replace the nodes which have a single child by this child.
	"""
	return [
	    node['children'][0] if len(node['children']) == 1 else node
	    for node in nodes
	]


class Peggy:
	def __init__(self, grammar, debug = False):

		jsonschema.validate(grammar, grammar_schema)

		self._grammar = grammar
		self._stack = None
		self._memoize = None
		self._count = 0
		self._last_state = None
		self._error = None
		self._debug = debug

		self.check_rules()
		self._recursive = mutually_recursive_rules(grammar)
		self._retried = retried_rules(grammar)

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

	def state_init(self, step, position, error = None):
		state = {}
		state['position'] = int(position)
		state['length'] = 0
		# length at the end of the last successful iteration
		state['consumed'] = 0
		state['index'] = 0
		state['count'] = 0
		state['error'] = error
		state['step'] = step
		try:
			if step['type'] == 'CALL':
				state['ast'] = step.get('ast', 'BUILD')
			else:
				state['ast'] = step.get('ast', 'SKIP')
		except:
			pprint.pprint(step)
			raise
		state['nodes'] = []
		state['children'] = []
		return state

	def position(self):
		if self._stack:
			return self._stack[-1]['position'] + self._stack[-1]['length']
		else:
			return 0

	def push(self, step, rule = None):
		"""
		Start to match a step, which is the content of `rule` if there is one.
		"""
		position = self.position()
		if (
		    'lookahead' in step and position < len(self._input)
		    and ord(self._input[position]) not in Range(step['lookahead'])
		):
			state = self.state_init(step, position, error = True)
		elif rule is not None:
			state = self.push_rule(step, rule, position)
		else:
			state = self.state_init(step, position)
		self._stack.append(state)
		return state

	def push_rule(self, step, rule, position):
		key = (rule, position)
		if key in self._active:
			# Left recursion: use the best match found so far. Whatever is being
			# matched since then depends on it, and must not be memoized.
			index = self._active[key]
			self._calls[index]['recursive'] = True
			for call in self._calls[index + 1:]:
				call['dependent'] = True
			return self._calls[index]['best']
		if key in self._memoize and not any(
		    (other, position) in self._active
		    for other in self._recursive[rule]
		):
			# Otherwise, the memoized result was found by matching this other
			# rule from scratch, instead of using its best match so far.
			return self._memoize[key]
		state = self.state_init(step, position)
		self._active[key] = len(self._calls)
		self._calls.append(
		    {
		        'key': key,
		        'state': state,
		        'best': self.state_init(step, position, error = True),
		        'recursive': False,
		        'dependent': False,
		    }
		)
		return state

	def pop(self):
		state = self._stack.pop()
		if not self._calls or state is not self._calls[-1]['state']:
			return state
		call = self._calls[-1]
		best = call['best']
		if state['error'] is False and (
		    best['error'] or state['length'] > best['length']
		):
			call['best'] = state
			if call['recursive']:
				# try to find a longer match based on this one
				call['recursive'] = False
				call['state'] = self.state_init(state['step'], state['position'])
				self._stack.append(call['state'])
				return self._last_state
		self._calls.pop()
		del self._active[call['key']]
		if call['key'][0] in self._retried and not call['dependent']:
			self._memoize[call['key']] = call['best']
		return call['best']

	def parse(self, input, name):
		if name not in self._grammar:
			raise ValueError('Undefined rule: {}'.format(name))
		self._stack = []
		# rules being matched, and the index of each of them by name and position
		self._calls = []
		self._active = {}
		self._memoize = {}
		self._count = 0
		self._error = None
		self._input = input
		try:
			return self.run(input, name)
		finally:
			# all of this grows with the input, and is useless from now on
			self._stack = None
			self._calls = None
			self._active = None
			self._memoize = None
			self._input = None
			self._last_state = None

	def run(self, input, name):
		self.push({
		    'type': 'CALL',
		    'data': name,
		    'ast': 'BUILD',
		})
		self._last_state = self.state_init({'ast': 'VOID', 'type': 'CALL'}, 0)
		while len(self._stack) > 0:
			position = self.position()
			head = self._stack[-1]
			if self._last_state['error'] is False and self._last_state['length'
			                                                           ] > 0:
				head['length'] += self._last_state['length']
				if self._last_state['ast'] == 'PRUNE':
					head['children'].extend(prune(self._last_state['nodes']))
				elif self._last_state['ast'] == 'BUILD':
					head['children'].extend(self._last_state['nodes'])
				elif self._last_state['ast'] == 'SKIP':
					head['children'].extend(self._last_state['children'])
				elif self._last_state['ast'] == 'VOID':
					pass
				else:
					raise NotImplementedError(
					    'ast mode \'{}\' not implemented'.format(
					        self._last_state['ast']
					    )
					)
			elif self._last_state['step']['type'] == 'CALL' and (
			    not self._error
			    or self._last_state['position'] > self._error['position']
			):
				self._error = dict(self._last_state)
			#if last_state.get('recursive', False):
			#	last_state['error'] = None

			if self._debug:
				print('########################')
				print('position:', position)
				if position < len(input):
					print('lookahead:', repr(input[position]))
				else:
					print('lookahead: EOF')
				print('stack length:', len(self._stack))
				pprint.pprint({'stack': self._stack})
				print('calls length:', len(self._calls))
				pprint.pprint({'calls': self._calls})
				pprint.pprint({'last_state': self._last_state})

			if head['error'] is None:
				if head['step']['type'] == 'SEQUENCE':
					if head['index'] >= 0 and self._last_state['error']:
						head['index'] = sys.maxsize
						# drop what was matched by the incomplete iteration
						head['length'] = head['prev_length']
						del head['children'][head['prev_children']:]
					else:
						if head['index'] < len(head['step']['data']):
							if head['index'] == 0:
								head['prev_length'] = head['length']
								head['prev_children'] = len(head['children'])
							next_state = self.push(
							    head['step']['data'][head['index']]
							)
							if head['ast'] == 'VOID':
								next_state['ast'] = 'VOID'
							head['index'] += 1
						else:
							head['index'] = 0
				elif head['step']['type'] == 'CHOICE':
					if head['index'] > 0 and not self._last_state['error']:
						head['index'] = 0
					else:
						if head['index'] < len(head['step']['data']):
							next_state = self.push(
							    head['step']['data'][head['index']]
							)
							if head['ast'] == 'VOID':
								next_state['ast'] = 'VOID'
							head['index'] += 1
						else:
							head['index'] = sys.maxsize
				elif head['step']['type'] == 'STRING':
					assert (head['index'] == 0)
					data_len = len(head['step']['data'])
					if position + data_len <= len(input) and input[
					    position:position + data_len] == head['step']['data']:
						head['length'] += data_len
						head['index'] = 0
					else:
						head['index'] = sys.maxsize
				elif head['step']['type'] == 'STRINGI':
					assert (head['index'] == 0)
					data_len = len(head['step']['data'])
					if position + data_len <= len(input) and input[
					    position:position + data_len].lower() == head['step']['data'].lower():
						head['length'] += data_len
						head['index'] = 0
					else:
						head['index'] = sys.maxsize
				elif head['step']['type'] == 'WILDCARD':
					assert (head['index'] == 0)
					data_len = 1
					if position + data_len <= len(input):
						head['length'] += data_len
						head['index'] = 0
					else:
						head['index'] = sys.maxsize
				elif head['step']['type'] == 'CALL':
					#assert(head['index'] == 0)
					rule = head['step']['data']
					if head['index'] > 0:
						assert (self._last_state['error'] is not None)
						if self._last_state['error']:
							head['index'] = sys.maxsize
						else:
							head['index'] = 0
					else:
						next_state = self.push(
						    self._grammar[rule]['data'], rule = rule
						)
						if ast_priority[self._grammar[rule]['ast']
						                ] > ast_priority[head['ast']]:
							head['ast'] = self._grammar[rule]['ast']
						#if head['ast'] == 'VOID':
						#	next_state['ast'] = 'VOID'
						head['index'] += 1
				elif head['step']['type'] == 'RANGE':
					assert (head['index'] == 0)
					assert (len(head['step']['data']) % 2 == 0)
					head['ast'] = 'VOID'
					if position < len(input) and ord(input[position]) in Range(head['step']['data']):
						head['length'] += 1
						head['index'] = 0
					else:
						head['index'] = sys.maxsize
				else:
					raise NotImplementedError(head['step'])

				self._last_state = self.state_init(
				    self._last_state['step'], self._last_state['position']
				)
				if head is self._stack[-1]:
					if head['index'] == sys.maxsize:
						head['error'] = True
						if head['count'] >= head['step'].get(
						    'min', 1
						) and head['count'] <= head['step'].get('max', 1):
							head['error'] = False
						if self._debug:
							print(
							    head['step'],
							    'of length %d has failed at %d' % (
							        head['length'],
							        head['position'],
							    )
							)
						if head['step'].get('predicate', None) is not None:
							head['error'] = not (
							    head['step']['predicate'] ^ head['error']
							)
							head['length'] = 0
					elif head['index'] == 0:
						head['error'] = False
						# An iteration which does not consume anything would be
						# repeated forever: it is the last one, and only counts
						# if it is needed to reach the minimum.
						empty = head['length'] == head['consumed']
						head['consumed'] = head['length']
						if head['ast'] in ['BUILD', 'PRUNE'] and not (
						    empty
						    and head['count'] >= head['step'].get('min', 1)
						):
							node = dict(head)
							del node['nodes']
							if head['nodes']:
								node['position'] = head['nodes'][-1][
								    'position'] + head['nodes'][-1]['length']
								node['length'] = head['position'] + head[
								    'length'] - node['position']
							head['nodes'].append(node)
							head['children'] = []
						head['count'] += 1
						if empty or head['count'] >= head['step'].get('max', 1):
							if self._debug:
								print(
								    head['step'], 'has succeeded at %d' %
								    (head['position'], )
								)
							if head['step'].get('predicate', None) is not None:
								head['error'] = not (
								    head['step']['predicate'] ^ head['error']
								)
								head['length'] = 0
						else:
							head['error'] = None
				if self._stack[-1]['error'] is not None:
					self._last_state = self.pop()
			self._count += 1
		if self._last_state['ast'] == 'PRUNE':
			# there is no parent to do it
			self._last_state['nodes'] = prune(self._last_state['nodes'])
		return self._last_state


def astdata(ast, data):
	return data[ast['position']:ast['position'] + ast['length']]


def astprint(state, data, indent = 0):
	# not recursive, as trees can be deeper than what Python allows
	todo = [(state, indent)]
	while todo:
		state, indent = todo.pop()
		name = ''
		if indent:
			name += '   ' * (indent - 1) + '+--'
		name += state['step']['type']
		if 'data' in state['step']:
			name += ':' + str(state['step']['data'])
		name += '[{}:{}]'.format(
		    state['position'], state['position'] + state['length']
		)
		if not state['children']:
			name += '<' + repr(astdata(state, data)) + '>'
		print(name)
		for child in reversed(state['children']):
			todo.append((child, indent + 1))
