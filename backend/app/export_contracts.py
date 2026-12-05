"""Export JSON Schema after changing contracts: python -m app.export_contracts."""
import argparse
import json
from pathlib import Path

from pydantic import TypeAdapter
from pydantic.json_schema import models_json_schema

from app import contracts

ROOT = Path(__file__).resolve().parents[2]


def contract_schema() -> dict:
    models = [value for value in vars(contracts).values()
              if isinstance(value, type) and issubclass(value, contracts.Contract)
              and value is not contracts.Contract]
    _, schema = models_json_schema([(model, 'validation') for model in models], title=f'Darwin Engine contracts v{contracts.CONTRACT_VERSION}')
    for name in ('Command', 'EngineEvent', 'Predicate', 'Interaction', 'Movement'):
        schema['$defs'][name] = TypeAdapter(getattr(contracts, name)).json_schema(ref_template='#/$defs/{model}')
        schema['$defs'][name].pop('$defs', None)
    return {'$schema': 'https://json-schema.org/draft/2020-12/schema', **schema}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    fixture_path = ROOT / 'contracts/fixtures/demo.json'
    contracts.FixtureBundle.model_validate_json(fixture_path.read_text())
    target = ROOT / 'contracts/schema.json'
    content = json.dumps(contract_schema(), indent=2) + '\n'
    if args.check:
        if not target.exists() or target.read_text() != content:
            raise SystemExit('JSON Schema export is stale. Run make contracts.')
    else:
        target.write_text(content)
        print(f'Validated MOCK fixture and wrote {target}')


if __name__ == '__main__':
    main()
