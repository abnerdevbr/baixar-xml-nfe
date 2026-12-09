from __future__ import annotations

from dataclasses import dataclass


MENSAGENS = {
    "chave_obrigatoria": "A chave não foi enviada",
    "chave_invalida": "A chave não tem 44 dígitos",
    "dv_invalido": "Dígito verificador não confere: confira se algum número foi copiado errado",
    "tipo_nao_suportado": "Esta chave não é de NF-e modelo 55",
    "data_fora_da_janela": "Nota emitida há mais de 3 meses: use o XML",
    "nao_encontrada": "Nota não localizada com essa chave",
    "limite_minuto": "Limite por minuto atingido, aguardando",
    "cota_404_ip": "Muitas chaves não encontradas hoje neste IP. Tente novamente amanhã ou use chave de API",
    "cota_cnpj": "Cota diária deste emitente esgotada",
    "chave_api_invalida": "A chave de API informada não existe ou foi apagada",
    "plano": "A conta da chave de API não está em plano Prata ou Ouro",
    "ip_nao_autorizado": "Esta chave de API não permite o seu endereço de internet",
    "xml_obrigatorio": "Pedido sem XML",
    "xml_invalido": "O arquivo não é XML de NF-e",
    "arquivo_grande": "XML acima de 1,5 MB",
    "falha_pdf": "Não foi possível montar o DANFE",
    "servico_indisponivel": "Serviço fora do ar no momento",
    "resposta_inesperada": "A resposta recebida não parece ser um XML de NF-e",
    "http_403": "A API recusou a solicitação. Verifique o plano da conta e a autorização do endereço IP.",
}

CODIGOS_PARA_ENCERRAR = {"cota_404_ip", "chave_api_invalida", "plano", "ip_nao_autorizado"}


@dataclass
class ApiError(Exception):
    code: str
    message: str
    status_code: int
    retry_after: float = 0.0
    retryable: bool = False
    fatal: bool = False

    def __str__(self) -> str:
        return self.message


def mensagem_erro(code: str, fallback: str = "") -> str:
    return MENSAGENS.get(code, fallback or f"Erro da API: {code}")
