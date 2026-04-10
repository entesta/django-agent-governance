import json
from django.test import RequestFactory
from agent_governance.decorators import redact_pii
from agent_governance.conf import governance_settings

def test_json_redaction():
    factory = RequestFactory()
    body = {
        "user_id": 123,
        "email": "test@demo.com",
        "nested": {
            "comment": "My phone is 555-123-4567"
        }
    }
    request = factory.post(
        '/api/test/',
        data=json.dumps(body),
        content_type='application/json'
    )
    
    @redact_pii
    def dummy_view(req):
        return "ok"
        
    dummy_view(request)
    
    # Assert smart dictionary cleaning
    sanitized = request.sanitized_data
    assert sanitized["email"] == "[EMAIL_ADDRESS_1]"
    assert sanitized["nested"]["comment"] == "My phone is[PHONE_NUMBER_1]"
    assert sanitized["user_id"] == 123
    
    # Assert map logic worked via the RedactionResult monkeypatch
    vault = request.redaction_result.map_vault
    assert "[EMAIL_ADDRESS_1]" in vault
    assert vault["[EMAIL_ADDRESS_1]"] == "test@demo.com"
