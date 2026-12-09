import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize('title', ['webaas', 'Webass', 'WebCanvas', 'PageArc', 'SiteGenie'])
def test_launcher_recognizes_running_backend_without_restarting(title, tmp_path):
    shell = shutil.which('powershell.exe')
    if not shell:
        pytest.skip('Windows PowerShell is required')
    launcher = Path(__file__).resolve().parents[1] / 'start-dev.ps1'
    command = f'''
    $ErrorActionPreference='Stop'
    function Invoke-RestMethod {{
        param($Uri, $TimeoutSec)
        if ($Uri -like '*/openapi.json') {{ return @{{info=@{{title='{title}'}}}} }}
        return @{{service='tablefront-dev-web'}}
    }}
    function Get-NetTCPConnection {{ throw 'Healthy services must be reused' }}
    function Start-Process {{ throw 'Healthy services must not restart' }}
    & '{launcher}' -NoBrowser
    '''
    result = subprocess.run([shell, '-NoProfile', '-Command', command], cwd=tmp_path,
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'ready at http://127.0.0.1:5174/login' in result.stdout
