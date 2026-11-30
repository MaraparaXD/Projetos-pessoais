import importlib.util
from pathlib import Path
import shutil

import pytest
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('configurar_base', ROOT / 'configurar.py')
config = importlib.util.module_from_spec(spec)
spec.loader.exec_module(config)


def preparar(pasta):
    pasta.mkdir(exist_ok=True)
    shutil.copy2(ROOT / '.env.exemplo', pasta / '.env.exemplo')
    return pasta


def test_setup_so_cria_segredos_novos_no_destino(tmp_path, capsys):
    pasta = preparar(tmp_path / 'nova')
    config.configurar(pasta)
    values = dotenv_values(pasta / '.env')
    saida = capsys.readouterr().out
    for chave in ('PAINEL_PASS', 'SESSION_SECRET', 'VERIFY_TOKEN'):
        assert len(values[chave]) >= 32
        assert values[chave] not in saida
    for chave in ('WA_TOKEN', 'WA_PHONE_ID', 'WA_APP_SECRET', 'DATABASE_URL'):
        assert values[chave] == ''


def test_setup_nao_sobrescreve_configuracao_existente(tmp_path):
    pasta = preparar(tmp_path / 'nova')
    config.configurar(pasta)
    antes = (pasta / '.env').read_bytes()
    with pytest.raises(SystemExit):
        config.configurar(pasta)
    assert (pasta / '.env').read_bytes() == antes


def test_instalacoes_tem_segredos_diferentes(tmp_path):
    a, b = preparar(tmp_path / 'a'), preparar(tmp_path / 'b')
    config.configurar(a); config.configurar(b)
    x, y = dotenv_values(a / '.env'), dotenv_values(b / '.env')
    assert all(x[k] != y[k] for k in ('PAINEL_PASS', 'SESSION_SECRET', 'VERIFY_TOKEN'))


def test_modelo_nao_tem_credenciais_preenchidas():
    values = dotenv_values(ROOT / '.env.exemplo')
    for chave in ('WA_TOKEN', 'WA_PHONE_ID', 'WA_APP_SECRET', 'DATABASE_URL',
                  'PAINEL_PASS', 'SESSION_SECRET', 'VERIFY_TOKEN', 'TOTP_SECRET', 'IA_API_KEY'):
        assert values[chave] == ''
    assert not (ROOT / '.env').exists()
