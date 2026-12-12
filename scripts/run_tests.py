"""Run unittest suite and record honest passed/failed/skipped results."""
import io
import json
import os
import platform
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.chdir(ROOT)
suite=unittest.defaultTestLoader.discover(str(ROOT/'tests'))
stream=io.StringIO()
result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
print(stream.getvalue())
report={'executed_at_utc':datetime.now(timezone.utc).isoformat(),'python':platform.python_version(),
        'tests_discovered':result.testsRun,'passed':result.testsRun-len(result.failures)-len(result.errors)-len(result.skipped),
        'failures':len(result.failures),'errors':len(result.errors),
        'skipped':[{'test':str(t),'reason':reason} for t,reason in result.skipped],
        'successful':result.wasSuccessful(),'live_api_tested':False,
        'output':stream.getvalue()}
(ROOT/'data/test_results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
sys.exit(0 if result.wasSuccessful() else 1)
