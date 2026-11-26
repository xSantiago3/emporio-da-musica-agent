"""Regras numéricas do manual de políticas, num único lugar.

O texto das políticas é recuperado pela ferramenta `buscar_politicas`; aqui ficam apenas
os números que o código precisa para calcular preços e prazos de forma determinística
(o LLM não faz conta). Cada constante cita a seção do manual de onde veio.
"""

from __future__ import annotations

# §3 Formas de pagamento
PIX_DESCONTO = 0.05  # 5% sobre o preço de tabela; não cumulativo com promoção (§6.2)
PARCELAS_MAX = 12
# §3.1 Regras de parcelamento: (até N parcelas, valor mínimo da parcela)
# "Até 3x: sem valor mínimo (exceto abaixo de R$ 50,00)" foi interpretado como parcela mínima
# de R$ 50,00 — ver README, seção de suposições.
FAIXAS_PARCELAMENTO = [(3, 50.0), (6, 80.0), (12, 100.0)]
COMBINAR_FORMAS_ACIMA_DE = 2000.0  # PIX + cartão permitido acima deste valor
BOLETO_COMPENSACAO_DIAS_UTEIS = 3

# §4 Trocas e devoluções / §8 Garantia
ARREPENDIMENTO_DIAS = 7  # corridos, a partir do recebimento (compras online)
REEMBOLSO_DIAS_UTEIS = 10
TROCA_DEFEITO_DIAS = 30  # corridos, a partir da compra
TROCA_PREFERENCIA_DIAS = 7
GARANTIA_LEGAL_DIAS = 90  # a partir do recebimento

# §5.1 Frete na região metropolitana de Campo Grande
FRETE_GRATIS_ACIMA_DE = 500.0
FRETE_FIXO_LOCAL = 35.0
PRAZO_LOCAL = "1 a 3 dias úteis (motoboy próprio; a loja liga antes de entregar)"
# Suposição: só o município de Campo Grande é tratado como região metropolitana.
CIDADES_LOCAIS = {"campo grande"}

# §5.2 Outras cidades
MODALIDADES_ENVIO = [
    {"modalidade": "PAC (Correios)", "prazo": "5 a 12 dias úteis"},
    {"modalidade": "SEDEX (Correios)", "prazo": "2 a 5 dias úteis"},
    {"modalidade": "Jadlog (.package)", "prazo": "3 a 8 dias úteis"},
]
# Instrumentos de grande porte que podem exigir cotação especial (§5.2: "baterias acústicas,
# pianos digitais, contrabaixos"). Interpretamos "contrabaixo" como o acústico (Cordas
# Orquestrais); baixo elétrico tem porte de guitarra.
CATEGORIAS_FRETE_ESPECIAL = {"Baterias e Percussão", "Teclados e Pianos", "Cordas Orquestrais"}

# §7.3 Reclamações
PRAZO_RETORNO_HUMANO = "24 horas úteis"

# §1.2 Dados da empresa (conflitos do manual resolvidos — ver README)
LOJA = {
    "nome": "Empório da Música",
    "slogan": "Sua música começa aqui.",
    "endereco": "Rua 14 de Maio, 3200 — Centro, Campo Grande - MS, CEP 79202-333",
    "telefone_whatsapp": "(67) 3341-4444",
    "email": "contato@emporiodamusica.com.br",
}
