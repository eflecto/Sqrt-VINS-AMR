"""Record the author's reported MNN clarification without claiming external verification."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
path = HERE/'author-data.json'
data = json.loads(path.read_text(encoding='utf-8'))
data['mnn_ai_policy_clarification'] = {
    'date':'2026-11-23',
    'source':'Direct user message reporting a clarification obtained from MNN organizers',
    'independently_verified':False,
    'user_statement':'я уточнил у организаторов, данная формулировка говорит о том, что запрещено полное получение научных результатов с ИИ, т.е полное автономное исследование, инструменты для написания текста т.е ИИ использовать допустимо, но с оговоркой что окончательный вариант будет отредактирован и написан человеком',
    'working_interpretation':'AI may assist drafting; final manuscript must be written/edited by a human author. Fully autonomous AI production of scientific results is not allowed.',
    'human_final_edit_confirmed':False,
    'action':'Prepare and review an MNN draft; do not certify final human authorship or submission compliance.'
}
path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
print(path)
