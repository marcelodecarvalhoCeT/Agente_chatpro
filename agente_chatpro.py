# ==============================================================================
# MÓDULOS E BIBLIOTECAS (IMPORTS)
# ==============================================================================
import os  
import pandas as pd  
from playwright.sync_api import sync_playwright  

# ==============================================================================
# VARIÁVEIS GLOBAIS (CONSTANTES)
# ==============================================================================
ARQUIVO_EXCEL = "11-09-2026-13-09-2026-report.xlsx"  
PASTA_DESTINO = r"C:\Users\argos\Downloads\temp\Marcelo Mello\LOGS\teste agente"
ARQUIVO_SAIDA = os.path.join(PASTA_DESTINO, "logs_aria11a13-09-26.txt")

# ==============================================================================
# SCRIPT DE EXTRAÇÃO DOM (JAVASCRIPT)
# Isolado em variável para manter o código limpo e facilitar manutenção
# ==============================================================================
JS_EXTRATOR_DOM = """() => {
    // Coleta todos os blocos diretos da área de mensagens
    const elementos = document.querySelectorAll('.chat-messages-article > div');
    const dadosMapeados = [];

    for (const el of elementos) {
        const textoBruto = el.innerText;
        // Ignora elementos invisíveis ou vazios renderizados no DOM
        if (!textoBruto || textoBruto.trim() === '') continue;
        
        let textoFinal = textoBruto.trim();
        const isAviso = el.classList.contains('msg-notice');
        
        // Raciocínio PRO: Validação explícita em vez de exclusão genérica
        const isMensagem = el.classList.contains('msg');
        const isEnviadoPorMim = el.classList.contains('msg--from-me');

        // Se é o bloco padrão de mensagem E não possui a flag de envio próprio, é do cliente
        if (isMensagem && !isEnviadoPorMim) {
            textoFinal = "USUARIO\\n" + textoFinal;
        }

        dadosMapeados.push({
            aviso: isAviso,
            texto: textoFinal
        });
    }
    
    return dadosMapeados;
}"""

# ==============================================================================
# FUNÇÃO PRINCIPAL
# ==============================================================================
def acessar_todas_as_mensagens():
    
    if not os.path.exists(ARQUIVO_EXCEL):
        print(f"Erro: O arquivo '{ARQUIVO_EXCEL}' não foi encontrado.")
        return

    os.makedirs(PASTA_DESTINO, exist_ok=True)

    # Coleta de todas as IDs sem limitação
    df = pd.read_excel(ARQUIVO_EXCEL)
    ids_alvo = df['id'].dropna().tolist()
    
    with sync_playwright() as p:
        caminho_sessao = os.path.join(os.getcwd(), "sessao_chatpro")
        
        context = p.chromium.launch_persistent_context(
            user_data_dir=caminho_sessao,  
            channel="chrome",             
            headless=False,                
            args=["--start-maximized"]    
        )
        
        page = context.pages[0] if context.pages else context.new_page()

        for indice, chat_id in enumerate(ids_alvo, 1):
            url_alvo = f"https://app.chatpro.com.br/chat/{chat_id}"
            print(f"\n[{indice}/{len(ids_alvo)}] Acessando conversa: {chat_id}")
            
            page.goto(url_alvo)
            
            try:
                # Carregamento e Navegação
                print("  -> Aguardando a página carregar...")
                page.wait_for_selector(".chat-messages-header", timeout=15000)
                page.wait_for_timeout(2000) 

                print("  -> Abrindo aba 'Todas as mensagens'...")
                page.locator(".chat-messages-header-buttons .button--empty").last.click()  
                page.wait_for_timeout(1000)
                page.locator('span:has-text("Todas as mensagens")').click()
                
                page.wait_for_selector(".chat-messages-article", timeout=10000)
                page.wait_for_timeout(2000)
                
                # Rolagem inteligente DOM-Aware
                print("  -> Buscando a área '.session-footer'...")
                try:
                    botao_carregar = page.locator(".session-footer").first
                    tentativas = 0      
                    limite_buscas = 20  
                    
                    while tentativas < limite_buscas:
                        if botao_carregar.is_visible():
                            botao_carregar.scroll_into_view_if_needed()
                            page.wait_for_timeout(1000)
                            break  
                        
                        for _ in range(4):
                            page.keyboard.press("PageUp")
                            page.wait_for_timeout(300)
                            
                        tentativas += 1
                        
                except Exception as err_scroll:
                    print(f"  -> Aviso na rolagem: {err_scroll}")
                
                # Injeção do Script JS Refatorado
                print("  -> Extraindo e classificando blocos via DOM...")
                dados_extraidos = page.evaluate(JS_EXTRATOR_DOM)

                # Regras de Negócio e Agrupamento
                sessoes_validas = []  
                sessao_atual = []     
                capturando = False    
                teve_aria = False     

                for item in dados_extraidos: 
                    texto = item["texto"]   
                    e_aviso = item["aviso"] 
                    
                    # Gatilho de Início
                    if e_aviso and "Sessão criada" in texto:
                        if capturando and teve_aria:
                            sessoes_validas.append("\n\n".join(sessao_atual))
                        
                        sessao_atual = [texto] 
                        capturando = True       
                        teve_aria = False       
                        continue                
                        
                    # Gatilho de Fim
                    if e_aviso and ("Sessão transferida" in texto or "Atendimento Finalizado" in texto or "transfer_to_human" in texto):
                        if capturando:
                            sessao_atual.append(texto)  
                            if teve_aria:
                                sessoes_validas.append("\n\n".join(sessao_atual)) 
                        
                        capturando = False
                        teve_aria = False
                        continue
                        
                    # Agrupamento de Conteúdo Validado
                    if capturando:
                        sessao_atual.append(texto)  
                        if "Aria (Assistente Grupo Argos)" in texto:
                            teve_aria = True  
                
                # Fechamento de resíduos (caso a conversa termine sem um aviso formal)
                if capturando and teve_aria:
                    sessoes_validas.append("\n\n".join(sessao_atual))

                # Gravação em Disco
                if sessoes_validas:
                    print(f"  -> {len(sessoes_validas)} bloco(s) salvo(s) com sucesso!")
                    with open(ARQUIVO_SAIDA, "a", encoding="utf-8") as f:
                        for sessao in sessoes_validas:
                            # Formatação idêntica ao modelo Sessão.txt
                            f.write(sessao)
                            f.write("\n\n")
                else:
                    print("  -> Nenhuma janela de atendimento da Ária encontrada.")
                
            except Exception as e:
                print(f"  -> Erro ao processar o ID {chat_id}. Erro: {e}")

        print("\nProcesso concluído com sucesso!")
        context.close()  

if __name__ == "__main__":
    acessar_todas_as_mensagens()