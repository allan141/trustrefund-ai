from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


@dataclass
class AnnualLimitResult:
    limite_anual_brl: Decimal
    total_reembolsado_ano: Decimal
    saldo_anual: Decimal
    valor_antes_limite: Decimal
    valor_final: Decimal
    limite_reduziu_valor: bool
    saldo_esgotado: bool


@dataclass
class BaseCalculationResult:
    valor_pago: Decimal
    teto_brl: Decimal
    base_calculo: Decimal
    percentual_coparticipacao: Decimal
    valor_coparticipacao: Decimal
    valor_apos_coparticipacao: Decimal
    teto_reduziu_valor: bool


def round_brl(
    valor: Decimal,
) -> Decimal:
    """
    Arredonda o valor monetário para duas casas decimais.

    Deve ser usado somente ao final da apuração.
    """
    return valor.quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )


def completed_enrollment_months(
    data_adesao: date,
    data_atendimento: date,
) -> int:
    """
    Calcula meses completos entre adesão e atendimento.
    """

    if data_atendimento < data_adesao:
        raise ValueError(
            "Data de atendimento anterior à adesão."
        )

    meses = (
        (data_atendimento.year - data_adesao.year) * 12
        + data_atendimento.month
        - data_adesao.month
    )

    if data_atendimento.day < data_adesao.day:
        meses -= 1

    return meses


def coinsurance_rate(
    plano: str,
    meses_adesao: int,
    data_atendimento: date | None = None,
) -> Decimal:
    """
    Retorna a coparticipação aplicável ao atendimento.

    Até 19/04/2026, aplica a tabela original do art. 44.
    A partir de 20/04/2026, aplica a redação dada pela
    Circular Normativa 02/2026, que alterou a tabela do
    art. 44 e determinou aplicação aos atendimentos
    realizados desde o início de sua vigência.

    O parâmetro data_atendimento é opcional somente para
    manter compatibilidade com chamadas antigas da função.
    Quando omitido, conserva-se a tabela original.
    """
    plano_normalizado = plano.strip().lower()

    if plano_normalizado not in {
        "pleno",
        "essencial",
    }:
        raise ValueError(
            f"Plano inválido: {plano}"
        )

    if meses_adesao < 0:
        raise ValueError(
            "Meses de adesão não pode ser negativo."
        )

    circular_02_2026_vigente = (
        data_atendimento is not None
        and data_atendimento >= date(2026, 4, 20)
    )

    if circular_02_2026_vigente:
        if plano_normalizado == "pleno":
            if meses_adesao <= 12:
                return Decimal("0.40")

            if meses_adesao <= 36:
                return Decimal("0.30")

            return Decimal("0.20")

        # Essencial — Circular 02/2026
        if meses_adesao <= 12:
            return Decimal("0.45")

        if meses_adesao <= 36:
            return Decimal("0.35")

        return Decimal("0.25")

    # Redação anterior do art. 44.
    if plano_normalizado == "pleno":
        if meses_adesao <= 12:
            return Decimal("0.30")

        if meses_adesao <= 36:
            return Decimal("0.20")

        return Decimal("0.10")

    # Essencial — redação anterior.
    if meses_adesao <= 12:
        return Decimal("0.35")

    if meses_adesao <= 36:
        return Decimal("0.25")

    return Decimal("0.15")


def calculate_base_reimbursement(
    valor_pago: Decimal,
    teto_brl: Decimal,
    plano: str,
    data_adesao: date,
    data_atendimento: date,
) -> BaseCalculationResult:

    if valor_pago < 0:
        raise ValueError(
            "Valor pago não pode ser negativo."
        )

    if teto_brl < 0:
        raise ValueError(
            "Teto não pode ser negativo."
        )

    # ART-43
    base_calculo = min(
        valor_pago,
        teto_brl,
    )

    teto_reduziu_valor = (
        valor_pago > teto_brl
    )

    meses = completed_enrollment_months(
        data_adesao=data_adesao,
        data_atendimento=data_atendimento,
    )

    # ART-44, considerando a vigência normativa
    # na data do atendimento.
    percentual = coinsurance_rate(
        plano=plano,
        meses_adesao=meses,
        data_atendimento=data_atendimento,
    )

    valor_coparticipacao = (
        base_calculo * percentual
    )

    valor_apos_coparticipacao = (
        base_calculo - valor_coparticipacao
    )

    # Não arredondamos aqui.
    # O arredondamento será feito somente
    # depois da aplicação do limite anual.

    return BaseCalculationResult(
        valor_pago=valor_pago,
        teto_brl=teto_brl,
        base_calculo=base_calculo,
        percentual_coparticipacao=percentual,
        valor_coparticipacao=valor_coparticipacao,
        valor_apos_coparticipacao=valor_apos_coparticipacao,
        teto_reduziu_valor=teto_reduziu_valor,
    )


def calculate_annual_limit_brl(
    valor_urs: Decimal,
) -> Decimal:
    # ART-45: 48 URS por ano civil
    return Decimal("48") * valor_urs


def sum_reimbursements_for_year(
    historico: dict,
    ano: int,
) -> Decimal:
    total = Decimal("0")

    pedidos = historico.get("pedidos", [])

    for pedido in pedidos:
        data = (
            pedido.get("data_atendimento")
            or pedido.get("data")
        )

        # O MCP usa "valor_reembolsado_brl".
        # Mantemos também os aliases anteriores por robustez.
        valor = (
            pedido.get("valor_reembolsado_brl")
            or pedido.get("valor_reembolso_brl")
            or pedido.get("valor_reembolsado")
            or pedido.get("valor")
        )

        if not data or valor is None:
            continue

        try:
            ano_pedido = int(
                str(data)[:4]
            )
        except (TypeError, ValueError):
            continue

        if ano_pedido != ano:
            continue

        try:
            total += Decimal(str(valor))
        except (InvalidOperation, ValueError):
            continue

    return total


def apply_annual_limit(
    valor_antes_limite: Decimal,
    valor_urs: Decimal,
    historico: dict,
    ano_atendimento: int,
) -> AnnualLimitResult:

    limite_anual = calculate_annual_limit_brl(
        valor_urs
    )

    total_reembolsado = sum_reimbursements_for_year(
        historico=historico,
        ano=ano_atendimento,
    )

    saldo = (
        limite_anual
        - total_reembolsado
    )

    if saldo < Decimal("0"):
        saldo = Decimal("0")

    if saldo == Decimal("0"):
        valor_final = Decimal("0")
        saldo_esgotado = True
        limite_reduziu = True

    elif valor_antes_limite > saldo:
        valor_final = saldo
        saldo_esgotado = False
        limite_reduziu = True

    else:
        valor_final = valor_antes_limite
        saldo_esgotado = False
        limite_reduziu = False

    # ART-47:
    # arredondamento monetário somente no final.
    valor_final = round_brl(
        valor_final
    )

    return AnnualLimitResult(
        limite_anual_brl=limite_anual,
        total_reembolsado_ano=total_reembolsado,
        saldo_anual=saldo,
        valor_antes_limite=valor_antes_limite,
        valor_final=valor_final,
        limite_reduziu_valor=limite_reduziu,
        saldo_esgotado=saldo_esgotado,
    )


def determine_decision(
    *,
    pendente_documento: bool = False,
    precisa_escalar: bool = False,
    saldo_esgotado: bool = False,
    teto_reduziu_valor: bool = False,
    limite_anual_reduziu_valor: bool = False,
) -> str:

    if precisa_escalar:
        return "ESCALADO_ANALISTA"

    if pendente_documento:
        return "PENDENTE_DOCUMENTO"

    if saldo_esgotado:
        return "NEGADO"

    if (
        teto_reduziu_valor
        or limite_anual_reduziu_valor
    ):
        return "APROVADO_PARCIAL"

    return "APROVADO"
