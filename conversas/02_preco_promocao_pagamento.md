# Preço, parcelamento, PIX, promoção e frete

> Gerado por `scripts/gerar_conversas.py` · modelo `openai/gpt-5.4-mini` · data/hora simulada: 25/03/2026 10:30 (Campo Grande)

**O que este exemplo demonstra**

- Consulta de preço de um modelo específico
- Condições de pagamento calculadas em código (PIX 5%, parcelas mínimas do §3.1)
- Promoção ativa: preço original + % + preço final, e PIX não cumulativo (§6.2)
- Regra de frete da região de Campo Grande (§5.1)

---

**🧑 Cliente:** Quanto custa o Takamine GD20?

<details><summary>🔧 Consultas ao sistema: <code>buscar_produtos</code></summary>

**buscar_produtos**(`{"consulta": "Takamine GD20", "apenas_disponiveis": true, "limite": 5}`)

```json
{
 "total_encontrado": 1,
 "produtos": [
  {
   "id": 95,
   "nome": "Takamine GD20 Dreadnought Natural",
   "categoria": "Violões",
   "preco": "R$ 2.199,00",
   "disponibilidade": "disponível",
   "estoque": 5,
   "specs": {
    "tampo": "Cedro Sólido",
    "fundo_e_laterais": "Sapele",
    "braco": "Mogno",
    "cordas": "aço",
    "escala": "650mm",
    "eletronica": "não",
    "cor": "Natural"
   }
  }
 ]
}
```

</details>

**🎸 Tom:**

> O Takamine GD20 Dreadnought Natural está por **R$ 2.199,00**.  
> • Violão aço  
> • Disponível agora, com **5 unidades** no estoque  
>
> Se quiser, também posso ver as condições de PIX, parcelamento e frete dele.  

**🧑 Cliente:** Consigo parcelar em 12x? E no PIX, quanto fica?

<details><summary>🔧 Consultas ao sistema: <code>calcular_condicoes_compra</code></summary>

**calcular_condicoes_compra**(`{"produto_id": 95, "quantidade": 1}`)

```json
{
 "produto": "Takamine GD20 Dreadnought Natural",
 "produto_id": 95,
 "quantidade": 1,
 "disponibilidade": "disponível",
 "preco": {
  "preco_tabela": "R$ 2.199,00"
 },
 "pix": {
  "valor": "R$ 2.089,05",
  "economia": "R$ 109,95",
  "observacao": "5% de desconto no PIX à vista."
 },
 "debito_ou_boleto": {
  "valor": "R$ 2.199,00",
  "observacao": "À vista; boleto compensa em até 3 dias úteis."
 },
 "cartao_credito": {
  "maximo": "12x de R$ 183,25 sem juros",
  "opcoes": [
   "1x de R$ 2.199,00",
   "3x de R$ 733,00",
   "6x de R$ 366,50",
   "10x de R$ 219,90",
   "12x de R$ 183,25"
  ],
  "regra": "Até 3x: parcela mín. R$ 50,00 · 4x a 6x: mín. R$ 80,00 · 7x a 12x: mín. R$ 100,00"
 },
 "combinar_formas": "Permitido combinar formas de pagamento (ex.: PIX + cartão).",
 "frete": {
  "campo_grande": {
   "regiao": "Região metropolitana de Campo Grande",
   "valor": "grátis",
   "prazo": "1 a 3 dias úteis (motoboy próprio; a loja liga antes de entregar)",
   "regra": "Grátis para pedidos acima de R$ 500,00; abaixo disso, taxa fixa de R$ 35,00."
  },
  "outras_cidades": {
   "regiao": "Outras cidades",
   "valor": "calculado pelo CEP de destino, peso e dimensões no fechamento do pedido",
   "modalidades": [
    {
     "modalidade": "PAC (Correios)",
     "prazo": "5 a 12 dias úteis"
    },
    {
     "modalidade": "SEDEX (Correios)",
     "prazo": "2 a 5 dias úteis"
    },
    {
     "modalidade": "Jadlog (.package)",
     "prazo": "3 a 8 dias úteis"
    }
   ],
   "observacao": "Todos os envios têm rastreamento e seguro incluído."
  }
 }
}
```

</details>

**🎸 Tom:**

> Consigo sim — em **12x sem juros** fica **12x de R$ 183,25**.  
> No PIX, ele sai por **R$ 2.089,05**.  
> • Economia no PIX: **R$ 109,95**  
>
> Se quiser, já te passo também o frete pra sua cidade.  

**🧑 Cliente:** Vi que o Crafter HT-100 tá em promoção. Se eu pagar no PIX ganho os 5% também?

<details><summary>🔧 Consultas ao sistema: <code>buscar_produtos</code>, <code>listar_promocoes</code></summary>

**buscar_produtos**(`{"consulta": "Crafter HT-100", "apenas_disponiveis": true, "limite": 5}`)

```json
{
 "total_encontrado": 1,
 "produtos": [
  {
   "id": 90,
   "nome": "Crafter HT-100 Folk Aço Natural",
   "categoria": "Violões",
   "preco": "R$ 2.399,00",
   "disponibilidade": "disponível",
   "promocao": {
    "nome": "Desconto Exclusivo",
    "desconto": "18%",
    "preco_original": "R$ 2.399,00",
    "preco_promocional": "R$ 1.967,18"
   },
   "estoque": 3,
   "specs": {
    "tampo": "Spruce Engelmann Sólido",
    "fundo_e_laterais": "Mogno",
    "braco": "Mogno",
    "cordas": "aço",
    "escala": "648mm",
    "eletronica": "não",
    "cor": "Natural"
   }
  }
 ]
}
```

**listar_promocoes**(`{"categoria": "Violões"}`)

```json
{
 "total": 2,
 "promocoes": [
  {
   "id": 90,
   "nome": "Crafter HT-100 Folk Aço Natural",
   "categoria": "Violões",
   "preco": "R$ 2.399,00",
   "disponibilidade": "disponível",
   "promocao": {
    "nome": "Desconto Exclusivo",
    "desconto": "18%",
    "preco_original": "R$ 2.399,00",
    "preco_promocional": "R$ 1.967,18"
   },
   "estoque": 3,
   "specs": {
    "tampo": "Spruce Engelmann Sólido",
    "fundo_e_laterais": "Mogno",
    "braco": "Mogno",
    "cordas": "aço",
    "escala": "648mm",
    "eletronica": "não",
    "cor": "Natural"
   }
  },
  {
   "id": 94,
   "nome": "Taylor 110e Dreadnought Natural",
   "categoria": "Violões",
   "preco": "R$ 5.999,00",
   "disponibilidade": "disponível",
   "promocao": {
    "nome": "Desconto Exclusivo",
    "desconto": "8%",
    "preco_original": "R$ 5.999,00",
    "preco_promocional": "R$ 5.519,08"
   },
   "estoque": 4,
   "specs": {
    "tampo": "Sitka Spruce Sólido",
    "fundo_e_laterais": "Walnut",
    "braco": "Tropical Mahogany",
    "cordas": "aço",
    "escala": "648mm",
    "eletronica": "sim",
    "cor": "Natural"
   }
  }
 ],
 "regras": "Promoções não são cumulativas: o desconto de 5% no PIX não vale sobre preço promocional."
}
```

</details>

**🎸 Tom:**

> Não, nesse caso **o 5% no PIX não acumula** com a promoção.  
> O Crafter HT-100 já está com **18% de desconto**, saindo de **R$ 2.399,00** por **R$ 1.967,18**.  
>
> Pela regra da loja, o PIX não soma em cima de preço promocional.  
> Se quiser, eu posso te dizer quanto fica no cartão ou calcular o frete.  

**🧑 Cliente:** Moro em Campo Grande, o frete do Crafter é grátis?

<details><summary>🔧 Consultas ao sistema: <code>calcular_condicoes_compra</code></summary>

**calcular_condicoes_compra**(`{"produto_id": 90, "quantidade": 1, "cidade": "Campo Grande"}`)

```json
{
 "produto": "Crafter HT-100 Folk Aço Natural",
 "produto_id": 90,
 "quantidade": 1,
 "disponibilidade": "disponível",
 "preco": {
  "preco_original": "R$ 2.399,00",
  "promocao": "Desconto Exclusivo (18% off)",
  "preco_promocional": "R$ 1.967,18"
 },
 "pix": {
  "valor": "R$ 1.967,18",
  "observacao": "Sem os 5% extras do PIX: promoções não são cumulativas (§6.2)."
 },
 "debito_ou_boleto": {
  "valor": "R$ 1.967,18",
  "observacao": "À vista; boleto compensa em até 3 dias úteis."
 },
 "cartao_credito": {
  "maximo": "12x de R$ 163,93 sem juros",
  "opcoes": [
   "1x de R$ 1.967,18",
   "3x de R$ 655,73",
   "6x de R$ 327,86",
   "10x de R$ 196,72",
   "12x de R$ 163,93"
  ],
  "regra": "Até 3x: parcela mín. R$ 50,00 · 4x a 6x: mín. R$ 80,00 · 7x a 12x: mín. R$ 100,00"
 },
 "frete": {
  "regiao": "Região metropolitana de Campo Grande",
  "valor": "grátis",
  "prazo": "1 a 3 dias úteis (motoboy próprio; a loja liga antes de entregar)",
  "regra": "Grátis para pedidos acima de R$ 500,00; abaixo disso, taxa fixa de R$ 35,00."
 }
}
```

</details>

**🎸 Tom:**

> Sim — para **Campo Grande e região metropolitana**, o frete é **grátis** nesse Crafter.  
> • Pedido acima de **R$ 500,00**: frete grátis  
> • Prazo: **1 a 3 dias úteis**  
> • A loja liga antes de entregar  
>
> No seu caso, ele está saindo por **R$ 1.967,18** na promoção.  
