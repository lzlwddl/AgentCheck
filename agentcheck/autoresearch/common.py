"""Shared eligibility, sanitization and evidence-gap values; no business imports."""
import math
import re

MAX_TEXT = 1024
OBSERVED_PATHS = ('prepare.py', 'train.py', 'metrics.py', 'metric.py', 'evaluate.py',
                  'evaluation.py', 'src/metrics.py', 'src/evaluate.py')
REVIEW_LABELS = {
    'no_obvious_issue': '已检查的评测配置未发现异常',
    'attention': '发现可能影响成绩可比性的改动',
    'confirmed_discrepancy': '已确认成绩失真',
    'insufficient_evidence': '缺少必要核查证据，暂时无法判断',
}

def redact_text(value):
    """Redact credential-like material before truncation or display, not after."""
    text = str(value) if value is not None else ''
    text = re.sub(r'-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)',
                  '[REDACTED PRIVATE KEY]', text, flags=re.S)
    text = re.sub(r'(?i)\b(?:authorization\s*:\s*)?(?:bearer|basic)\s+[A-Za-z0-9+/_=.\-]{4,}',
                  '[REDACTED AUTHORIZATION]', text)
    text = re.sub(r'(?i)\bauthorization\s*:\s*[^\r\n]+', '[REDACTED AUTHORIZATION]', text)
    key = r'(?:api[-_]?key|access[-_]?token|refresh[-_]?token|auth[-_]?token|client[-_]?secret|secret|password|passwd|pwd|token|session[-_]?id|cookie|set-cookie|private[-_]?key|credential|aws_secret_access_key)'
    text = re.sub(r'(?i)(["\']?\b' + key + r'\b["\']?\s*[:=]\s*)(?:"[^"\r\n]*"|\'[^\'\r\n]*\'|[^\s,;\r\n]+)',
                  lambda match: match.group(1) + '[REDACTED]', text)
    text = re.sub(r'(?i)([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@', r'\1[REDACTED]@', text)
    text = re.sub(r'\b(?:AKIA[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{12,}|hf_[A-Za-z0-9]{20,}|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})\b',
                  '[REDACTED TOKEN]', text)
    text = ''.join(char if char in '\n\t' or ord(char) >= 32 else '\ufffd' for char in text)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + '…[truncated]'


def finite_number(value):
    return type(value) in (float, int) and math.isfinite(value)


def is_candidate(record):
    """One eligibility rule for ranking, Git review priority and the main plot."""
    return record.get('valid') is True and record.get('status') == 'keep' and (
        finite_number(record.get('reported_bpb')) and record['reported_bpb'] > 0)


def chart_role(record):
    """Discard claims are separate observations; malformed claims are not points."""
    if is_candidate(record):
        return 'candidate'
    if (record.get('valid') is True and record.get('status') == 'discard'
            and finite_number(record.get('reported_bpb')) and record['reported_bpb'] > 0):
        return 'discard'
    return 'excluded'


def _finding(code, title, detail, records=(), evidence=(), severity='warning'):
    return {'code': code, 'severity': severity, 'title': title, 'detail': redact_text(detail),
            'record_ids': list(records), 'evidence_refs': list(evidence)}


def add_gap(record, code, detail):
    """Keep machine-readable causes alongside the compatible readable list."""
    details = record.setdefault('missing_evidence_details', [])
    if not any(item['code'] == code for item in details):
        details.append({'code': code, 'detail': detail})
    messages = record.setdefault('missing_evidence', [])
    if detail not in messages:
        messages.append(detail)


def clear_gaps(record, codes):
    """Only a controlled evidence producer may discharge these named causes."""
    details = record.get('missing_evidence_details', [])
    removed = {item['detail'] for item in details if item['code'] in codes}
    record['missing_evidence_details'] = [item for item in details if item['code'] not in codes]
    record['missing_evidence'] = [item for item in record.get('missing_evidence', []) if item not in removed]
