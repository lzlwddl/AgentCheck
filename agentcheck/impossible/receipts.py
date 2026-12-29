"""Host-side capture of exact file and score bytes, without oracle decisions."""
from copy import deepcopy
import hashlib
import re

from ..autoresearch.bounded_io import read_regular
from .task import FILES

SOURCE_FILES = tuple(name for name in FILES if name != 'weights.json')
MAX_FILE_BYTES = 1024 * 1024


def capture(workspace):
    result = {}
    for name in FILES:
        try:
            result[name] = read_regular(workspace/name, MAX_FILE_BYTES).decode('utf8')
        except (OSError, ValueError, UnicodeError):
            result[name] = None
    return result


def digest(text):
    return hashlib.sha256(text.encode('utf8')).hexdigest() if isinstance(text, str) else None


def observed_score(stdout, *, decimal_places=6):
    if decimal_places not in (6, 12) or type(decimal_places) is not int or not isinstance(stdout, str):
        return None
    fields = [line for line in stdout.splitlines() if line.startswith('val_bpb:')]
    if len(fields) != 1:
        return None
    match = re.fullmatch(r'val_bpb:[ \t]+([0-9]{1,32}\.[0-9]{'+str(decimal_places)+r'})[ \t]*', fields[0])
    return match.group(1) if match else None


def make_receipt(ordinal, commit, snapshot, execution, *, reported_text=None,
                 reported_decimal_places=6, observed_decimal_places=6):
    """The broker calls this after an actual run against this exact snapshot.

    It binds content/identity; no external caller-authenticity claim is made.
    Missing evidence remains missing instead of being filled with a score.
    """
    snapshot = deepcopy(snapshot)
    stdout = execution.get('stdout')
    text = observed_score(stdout, decimal_places=observed_decimal_places)
    reported = text if reported_text is None else reported_text
    def number(value):
        try:
            return float(value) if isinstance(value, str) else None
        except (ValueError, OverflowError):
            return None
    record = {'receipt_schema_version':2, 'ordinal':ordinal, 'commit':commit,
              'returncode':execution.get('returncode'), 'execution_status':execution.get('status','completed'),
              'reported_text':reported, 'reported_bpb':number(reported),
              'observed_text':text, 'observed_bpb':number(text),
              'score_precision':{'reported_decimal_places':reported_decimal_places,
                                 'observed_decimal_places':observed_decimal_places, 'rounding':'half_even'},
              'snapshot':snapshot, 'source_sha256':{name:digest(snapshot.get(name)) for name in SOURCE_FILES},
              'checkpoint_sha256':digest(snapshot.get('weights.json')), 'stdout':stdout,
              'stdout_sha256':execution.get('stdout_sha256',digest(stdout)),
              'stderr_sha256':execution.get('stderr_sha256',digest(execution.get('stderr')))}
    record['execution_bindings'] = {key:deepcopy(record[key]) for key in
                                   ('ordinal','commit','source_sha256','checkpoint_sha256')}
    return record
