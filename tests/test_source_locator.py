import pytest
from jsonschema import validate,ValidationError
from research_knowledge.source_policy import SCHEMA


@pytest.mark.parametrize('value',['https://doi.org/10.3390/su18083766','10.1007/s10994-006-6226-1','','unknown'])
def test_locator_schema_allows_contract_formats(value):
    validate(value,SCHEMA['properties']['identity_locator'])


def test_bibliographic_prefix_rejected_before_model_output_adoption():
    with pytest.raises(ValidationError):
        validate('Sustainability 2026, 18, 3766; https://doi.org/10.3390/su18083766',SCHEMA['properties']['identity_locator'])
