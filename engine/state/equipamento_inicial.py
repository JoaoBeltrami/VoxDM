"""
Equipamento inicial por classe (SRD 5.1).

GERADO por `ingestor/gerar_equipamento_inicial.py` — NÃO editar à mão.
Só o equipamento FIXO. As opções de escolha do SRD ('escolha uma arma
marcial') NÃO entram: escolher pelo jogador seria decidir a build dele.
"""

from typing import Any

EQUIPAMENTO_INICIAL: dict[str, list[dict[str, Any]]] = {'Bard': [{'nome': 'Armadura de couro', 'quantidade': 1}, {'nome': 'Adaga', 'quantidade': 1}],
 'Warlock': [{'nome': 'Adaga', 'quantidade': 2}, {'nome': 'Armadura de couro', 'quantidade': 1}],
 'Barbarian': [{'nome': 'Mochila de explorador', 'quantidade': 1},
             {'nome': 'Azagaia', 'quantidade': 4}],
 'Cleric': [{'nome': 'Escudo', 'quantidade': 1}],
 'Druid': [{'nome': 'Armadura de couro', 'quantidade': 1},
            {'nome': 'Mochila de explorador', 'quantidade': 1}],
 'Sorcerer': [{'nome': 'Adaga', 'quantidade': 2}],
 'Fighter': [],
 'Rogue': [{'nome': 'Armadura de couro', 'quantidade': 1},
            {'nome': 'Adaga', 'quantidade': 2},
            {'nome': 'Ferramentas de ladrão', 'quantidade': 1}],
 'Wizard': [{'nome': 'Grimório', 'quantidade': 1}],
 'Monk': [{'nome': 'Dardo', 'quantidade': 10}],
 'Paladin': [{'nome': 'Cota de malha', 'quantidade': 1}],
 'Ranger': [{'nome': 'Arco longo', 'quantidade': 1}, {'nome': 'Flecha', 'quantidade': 20}]}
