import json
from openai import AsyncOpenAI
from shared.config import MODEL, api_key

class ResponsesModel:
    async def respond(self, history, tools, instructions):
        async with AsyncOpenAI(api_key=api_key(), timeout=60, max_retries=1) as client:
            result = await client.responses.create(
                model=MODEL, input=history, tools=tools, instructions=instructions,
                parallel_tool_calls=False, store=False)
        return [item.model_dump(exclude_none=True) for item in result.output]

def functions(tools, allowed):
    return [{'type': 'function', 'name': t.name, 'description': t.description or t.name,
             'parameters': t.input_schema, 'strict': False} for t in tools if t.name in allowed]

async def agent_loop(model, history, tools, instructions, execute):
    """Preserve all Responses items, including reasoning items and call IDs."""
    for _ in range(12):
        output = await model.respond(history, tools, instructions)
        history.extend(output)
        calls = [x for x in output if x.get('type') == 'function_call']
        if not calls:
            return '\n'.join(c.get('text', '') for x in output if x.get('type') == 'message'
                             for c in x.get('content', []) if c.get('type') == 'output_text')
        for call in calls:
            try:
                result = await execute(call['name'], json.loads(call['arguments']))
            except Exception as exc:
                result = {'error': str(exc)}
            history.append({'type': 'function_call_output', 'call_id': call['call_id'],
                            'output': json.dumps(result, ensure_ascii=False)})
    raise ValueError('Превышено число шагов агента. Повторите запрос.')
