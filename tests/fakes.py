"""Model substitutes live only in tests; Excel MCP is never mocked."""
import json

def call(name, args):
    return [{'type': 'function_call', 'name': name, 'call_id': 'call_' + name,
             'arguments': json.dumps(args, ensure_ascii=False)}]

def text(value):
    return [{'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': value}]}]

class ScriptedModel:
    def __init__(self, *steps):
        self.steps = list(steps)
        self.seen = []

    async def respond(self, history, tools, instructions):
        self.seen.append(list(history))
        assert self.steps, 'Model script exhausted'
        step = self.steps.pop(0)
        return step(history) if callable(step) else step

READ = call('read_range', {'path': 'requests.xlsx', 'sheet': 'Заявки'})

def write(at, rows, **extra):
    return call('write_range', {'path': 'requests.xlsx', 'sheet': 'Заявки', 'at': at, 'rows': rows, **extra})

def state():
    return {'history': [], 'messages': [], 'logs': [], 'pending': None}
