#!/usr/bin/env python3
"""
Gerador do PDF de producao audiovisual:
O OLHO DA SOBERANIA ETERNA - SALOCIN VS. VANASTRIA: O DESAFIO DO FUNDADOR
"""

import os
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm, cm
from reportlab.lib.colors import HexColor, black, white, Color
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Image, PageBreak,
    Table, TableStyle, KeepTogether, Frame, PageTemplate
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus.flowables import HRFlowable
from PIL import Image as PILImage
import math

# ============================================================
# CONFIGURACAO
# ============================================================

BASE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(BASE, 'assets')
OUTPUT = os.path.join(BASE, 'O_Olho_da_Soberania_Eterna_Documento_de_Producao.pdf')

W, H = A4  # 210mm x 297mm
MARGIN_L = 20*mm
MARGIN_R = 20*mm
MARGIN_T = 18*mm
MARGIN_B = 20*mm

# Cores tematicas
COR_VIOLETA = HexColor('#6B3FA0')
COR_VIOLETA_ESCURO = HexColor('#3A1F5E')
COR_DOURADO = HexColor('#C9A84C')
COR_PRATEADO = HexColor('#B0B0B8')
COR_VERMELHO_VINHO = HexColor('#722F37')
COR_PRETO = HexColor('#0D0D0D')
COR_CINZA_ESCURO = HexColor('#1A1A2E')
COR_CINZA_MEDIO = HexColor('#2D2D44')
COR_FUNDO_ESCURO = HexColor('#0A0A14')
COR_TEXTO_CLARO = HexColor('#E8E8F0')
COR_TEXTO_MEDIO = HexColor('#B0B0C0')

# ============================================================
# FONTES
# ============================================================

FONT_DIR = '/usr/share/fonts/truetype/dejavu/'

def registrar_fontes():
    try:
        pdfmetrics.registerFont(TTFont('DejaVuSerif', os.path.join(FONT_DIR, 'DejaVuSerif.ttf')))
        pdfmetrics.registerFont(TTFont('DejaVuSerif-Bold', os.path.join(FONT_DIR, 'DejaVuSerif-Bold.ttf')))
        pdfmetrics.registerFont(TTFont('DejaVuSans', os.path.join(FONT_DIR, 'DejaVuSans.ttf')))
        pdfmetrics.registerFont(TTFont('DejaVuSans-Bold', os.path.join(FONT_DIR, 'DejaVuSans-Bold.ttf')))
    except Exception as e:
        print(f"Aviso fonte: {e}")

registrar_fontes()

# ============================================================
# ESTILOS
# ============================================================

def criar_estilos():
    estilos = getSampleStyleSheet()
    
    estilos.add(ParagraphStyle(
        'TituloCapa',
        fontName='DejaVuSerif-Bold',
        fontSize=28,
        leading=34,
        textColor=COR_DOURADO,
        alignment=TA_CENTER,
        spaceAfter=6*mm,
    ))
    
    estilos.add(ParagraphStyle(
        'SubtituloCapa',
        fontName='DejaVuSerif',
        fontSize=16,
        leading=22,
        textColor=COR_TEXTO_CLARO,
        alignment=TA_CENTER,
        spaceAfter=4*mm,
    ))
    
    estilos.add(ParagraphStyle(
        'TituloSecao',
        fontName='DejaVuSerif-Bold',
        fontSize=20,
        leading=26,
        textColor=COR_DOURADO,
        spaceBefore=10*mm,
        spaceAfter=5*mm,
        borderPadding=0,
    ))
    
    estilos.add(ParagraphStyle(
        'SubtituloSecao',
        fontName='DejaVuSerif-Bold',
        fontSize=14,
        leading=20,
        textColor=COR_VIOLETA,
        spaceBefore=6*mm,
        spaceAfter=3*mm,
    ))
    
    estilos.add(ParagraphStyle(
        'SubtituloCena',
        fontName='DejaVuSerif-Bold',
        fontSize=15,
        leading=22,
        textColor=COR_DOURADO,
        spaceBefore=8*mm,
        spaceAfter=4*mm,
    ))
    
    estilos.add(ParagraphStyle(
        'TextoNormal',
        fontName='DejaVuSerif',
        fontSize=10.5,
        leading=16,
        textColor=COR_TEXTO_CLARO,
        alignment=TA_JUSTIFY,
        spaceAfter=3*mm,
    ))
    
    estilos.add(ParagraphStyle(
        'TextoNormalClaro',
        fontName='DejaVuSerif',
        fontSize=10.5,
        leading=16,
        textColor=COR_TEXTO_CLARO,
        alignment=TA_LEFT,
        spaceAfter=3*mm,
    ))
    
    estilos.add(ParagraphStyle(
        'TextoItalico',
        fontName='DejaVuSerif',
        fontSize=10.5,
        leading=16,
        textColor=COR_TEXTO_MEDIO,
        alignment=TA_JUSTIFY,
        spaceAfter=3*mm,
    ))
    
    estilos.add(ParagraphStyle(
        'NotaCanonica',
        fontName='DejaVuSans',
        fontSize=9,
        leading=13,
        textColor=COR_VERMELHO_VINHO,
        alignment=TA_JUSTIFY,
        spaceAfter=2*mm,
        borderWidth=1,
        borderColor=COR_VERMELHO_VINHO,
        borderPadding=6,
        backColor=HexColor('#1A0A0E'),
    ))
    
    estilos.add(ParagraphStyle(
        'NotaInfo',
        fontName='DejaVuSans',
        fontSize=9,
        leading=13,
        textColor=COR_DOURADO,
        alignment=TA_JUSTIFY,
        spaceAfter=2*mm,
        borderWidth=1,
        borderColor=COR_DOURADO,
        borderPadding=6,
        backColor=HexColor('#1A1810'),
    ))
    
    estilos.add(ParagraphStyle(
        'FichaTitulo',
        fontName='DejaVuSerif-Bold',
        fontSize=13,
        leading=18,
        textColor=COR_DOURADO,
        spaceAfter=2*mm,
    ))
    
    estilos.add(ParagraphStyle(
        'FichaItem',
        fontName='DejaVuSerif',
        fontSize=10,
        leading=14,
        textColor=COR_TEXTO_CLARO,
        spaceAfter=1.5*mm,
        leftIndent=5*mm,
    ))
    
    estilos.add(ParagraphStyle(
        'FichaLabel',
        fontName='DejaVuSans-Bold',
        fontSize=9.5,
        leading=14,
        textColor=COR_VIOLETA,
    ))
    
    estilos.add(ParagraphStyle(
        'FichaValor',
        fontName='DejaVuSerif',
        fontSize=10,
        leading=14,
        textColor=COR_TEXTO_CLARO,
    ))
    
    estilos.add(ParagraphStyle(
        'PromptBox',
        fontName='DejaVuSans',
        fontSize=8.5,
        leading=12,
        textColor=COR_TEXTO_CLARO,
        alignment=TA_LEFT,
        spaceAfter=2*mm,
        borderWidth=1,
        borderColor=COR_CINZA_MEDIO,
        borderPadding=6,
        backColor=COR_CINZA_ESCURO,
    ))
    
    estilos.add(ParagraphStyle(
        'ListaItem',
        fontName='DejaVuSerif',
        fontSize=10,
        leading=15,
        textColor=COR_TEXTO_CLARO,
        spaceAfter=1.5*mm,
        leftIndent=8*mm,
        firstLineIndent=-3*mm,
    ))
    
    estilos.add(ParagraphStyle(
        'Rodape',
        fontName='DejaVuSans',
        fontSize=7.5,
        leading=10,
        textColor=COR_TEXTO_MEDIO,
        alignment=TA_CENTER,
    ))
    
    estilos.add(ParagraphStyle(
        'SumarioItem',
        fontName='DejaVuSerif',
        fontSize=11,
        leading=17,
        textColor=COR_TEXTO_CLARO,
        spaceAfter=2*mm,
    ))
    
    estilos.add(ParagraphStyle(
        'CheckItem',
        fontName='DejaVuSans',
        fontSize=10,
        leading=15,
        textColor=COR_TEXTO_CLARO,
        spaceAfter=2*mm,
        leftIndent=5*mm,
    ))
    
    return estilos

# ============================================================
# FUNCOES AUXILIARES
# ============================================================

def img_path(name):
    return os.path.join(ASSETS, name)

def img_exists(name):
    return os.path.exists(img_path(name))

def redimensionar_img(name, width_mm):
    """Redimensiona imagem para largura fixa, mantendo proporcao."""
    path = img_path(name)
    if not os.path.exists(path):
        return None
    pil = PILImage.open(path)
    w, h = pil.size
    target_w = width_mm * mm
    ratio = target_w / w
    new_h = h * ratio
    return Image(path, width=target_w, height=new_h)

def separador():
    return HRFlowable(
        width="80%",
        thickness=0.5,
        color=COR_VIOLETA_ESCURO,
        spaceBefore=4*mm,
        spaceAfter=4*mm,
    )

def separador_dourado():
    return HRFlowable(
        width="60%",
        thickness=1,
        color=COR_DOURADO,
        spaceBefore=5*mm,
        spaceAfter=5*mm,
    )

def nota_canonica(texto):
    estilos = criar_estilos()
    return Paragraph(f"<b>AVISO CANONICO:</b> {texto}", estilos['NotaCanonica'])

def nota_info(texto):
    estilos = criar_estilos()
    return Paragraph(f"<b>NOTA:</b> {texto}", estilos['NotaInfo'])

def ficha_linha(label, valor):
    estilos = criar_estilos()
    return Paragraph(
        f'<font name="DejaVuSans-Bold" color="#6B3FA0">{label}:</font> '
        f'<font name="DejaVuSerif" color="#E8E8F0">{valor}</font>',
        estilos['FichaItem']
    )

# ============================================================
# HEADER / FOOTER POR PAGINA
# ============================================================

def header_footer(canvas, doc):
    canvas.saveState()
    # Linha dourada no topo
    canvas.setStrokeColor(COR_DOURADO)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN_L, H - MARGIN_T + 6*mm, W - MARGIN_R, H - MARGIN_T + 6*mm)
    
    # Rodape
    canvas.setFont('DejaVuSans', 7.5)
    canvas.setFillColor(COR_TEXTO_MEDIO)
    canvas.drawCentredString(W/2, 12*mm, f"O Olho da Soberania Eterna | Documento de Producao Audiovisual | Pagina {doc.page}")
    
    # Linha rodape
    canvas.setStrokeColor(COR_VIOLETA_ESCURO)
    canvas.line(MARGIN_L, 18*mm, W - MARGIN_R, 18*mm)
    
    canvas.restoreState()

def capa_header_footer(canvas, doc):
    canvas.saveState()
    canvas.restoreState()

# ============================================================
# CONTEUDO DO DOCUMENTO
# ============================================================

def montar_documento():
    estilos = criar_estilos()
    elementos = []
    
    # ========================================
    # 1. CAPA
    # ========================================
    
    elementos.append(Spacer(1, 5*mm))
    
    if img_exists('00_capa.png'):
        img = redimensionar_img('00_capa.png', 170)
        if img:
            elementos.append(img)
            elementos.append(Spacer(1, 10*mm))
    
    elementos.append(Spacer(1, 5*mm))
    elementos.append(separador_dourado())
    elementos.append(Spacer(1, 8*mm))
    
    elementos.append(Paragraph(
        "O OLHO DA SOBERANIA ETERNA",
        estilos['TituloCapa']
    ))
    
    elementos.append(Paragraph(
        "SALOCIN VS. VANASTRIA",
        estilos['SubtituloCapa']
    ))
    
    elementos.append(Paragraph(
        "O DESAFIO DO FUNDADOR",
        estilos['SubtituloCapa']
    ))
    
    elementos.append(Spacer(1, 8*mm))
    elementos.append(separador_dourado())
    elementos.append(Spacer(1, 8*mm))
    
    elementos.append(Paragraph(
        "DOCUMENTO DE PRODUCAO AUDIOVISUAL<br/>"
        "Curta-Metragem de Anime Cinematografico<br/>"
        "Para uso na plataforma Framia (framia.converge.ai)",
        estilos['SubtituloCapa']
    ))
    
    elementos.append(Spacer(1, 12*mm))
    
    elementos.append(Paragraph(
        "Classificacao: Fantasia Cosmica / Combate Sobrenatural<br/>"
        "Duracao estimada: 90 a 120 segundos | 8 cenas<br/>"
        "Formato: 16:9 | 4K | 24 FPS<br/>"
        "Versao: 1.0 | Dezembro de 2026",
        estilos['Rodape']
    ))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 2. SUMARIO
    # ========================================
    
    elementos.append(Spacer(1, 5*mm))
    elementos.append(Paragraph("SUMARIO", estilos['TituloSecao']))
    elementos.append(separador())
    
    sumario = [
        ("1.", "Especificacoes Tecnicas do Curta"),
        ("2.", "Ficha Completa de Salocin — O Soberano Fundador"),
        ("3.", "Ficha Completa de Vanastria — O Descendente Adaptativo"),
        ("4.", "Referencias Visuais"),
        ("5.", "Regras Obrigatorias de Continuidade"),
        ("6.", "Roteiro Completo — Oito Cenas"),
        ("7.", "Direcao de Camera e Animacao"),
        ("8.", "Direcao de Audio"),
        ("9.", "Prompt-Mestre em Ingles para o Framia"),
        ("10.", "Prompts Individuais de Cada Cena"),
        ("11.", "Notas sobre Elementos Canonicos e Provisorios"),
        ("12.", "Checklist de Controle de Qualidade"),
    ]
    
    for num, item in sumario:
        elementos.append(Paragraph(
            f'<font name="DejaVuSans-Bold" color="#C9A84C">{num}</font> {item}',
            estilos['SumarioItem']
        ))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 3. ESPECIFICACOES TECNICAS
    # ========================================
    
    elementos.append(Paragraph("1. ESPECIFICACOES TECNICAS DO CURTA", estilos['TituloSecao']))
    elementos.append(separador())
    
    specs = [
        ("Formato", "Anime cinematografico de alta qualidade"),
        ("Proporcao de tela", "16:9 (widescreen)"),
        ("Resolucao desejada", "4K (3840 x 2160)"),
        ("Taxa de quadros", "24 FPS"),
        ("Duracao estimada", "90 a 120 segundos"),
        ("Quantidade de cenas", "8 cenas"),
        ("Estetica", "Fantasia cosmica, combate sobrenatural, escala dimensional, atmosfera epica"),
        ("Trilha sonora", "Orquestral com coral cinematografico, crescendo progressivo e momentos de silencio estrategico"),
        ("Qualidade visual", "Alta definicao, iluminacao cinematografica, efeitos detalhados, animacao fluida"),
        ("Plataforma de geracao", "Framia (framia.converge.ai/pt/start/)"),
        ("Idioma dos dialogos", "Portugues brasileiro"),
        ("Sincronizacao labial", "Sim, necessaria"),
    ]
    
    for label, valor in specs:
        elementos.append(Paragraph(
            f'<font name="DejaVuSans-Bold" color="#6B3FA0">{label}:</font> '
            f'<font name="DejaVuSerif" color="#E8E8F0">{valor}</font>',
            estilos['FichaItem']
        ))
    
    elementos.append(Spacer(1, 4*mm))
    elementos.append(Paragraph(
        "A luta deve transmitir a diferenca fundamental entre um combatente que evolui continuamente "
        "para responder as condicoes (Vanastria) e um soberano que nao precisa demonstrar sua autoridade "
        "por meio de exageros (Salocin). A escala do combate deve ser grandiosa, mas a coreografia "
        "deve permanecer compreensivel e legivel em cada momento.",
        estilos['TextoNormal']
    ))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 4. FICHA DE SALOCIN
    # ========================================
    
    elementos.append(Paragraph("2. FICHA COMPLETA DE SALOCIN", estilos['TituloSecao']))
    elementos.append(Paragraph("O SOBERANO FUNDADOR", estilos['SubtituloSecao']))
    elementos.append(separador())
    
    # Imagem de referencia de Salocin
    if img_exists('01_salocin.png'):
        img = redimensionar_img('01_salocin.png', 100)
        if img:
            elementos.append(img)
            elementos.append(Spacer(1, 4*mm))
    
    elementos.append(Paragraph("IDENTIDADE CANONICA", estilos['SubtituloSecao']))
    
    elementos.append(Paragraph(
        "Salocin e o soberano fundador associado ao Vensalocin, tambem conhecido como Olho da "
        "Soberania Eterna. E o primeiro portador do Vensalocin, o criador do proprio olho em uma "
        "linha temporal futura e o soberano maximo entre as criaturas da historia. Nenhum personagem "
        "da propria ficcao o supera de forma canonica.",
        estilos['TextoNormal']
    ))
    
    elementos.append(nota_canonica(
        "Salocin e explicitamente cristao na lore. Ele leva uma mini-Biblia da Terra, ora sem parar, "
        "jamais dorme sem se voltar a Deus e recusa a ideia de ser chamado de deus. Entidades acima "
        "do Vensalocin existem na doctrina do personagem — Deus Pai, Jesus Cristo e o Espirito Santo "
        "estao acima de tudo. O Vensalocin e a criacao mais elevada da linhagem de Salocin, mas "
        "continua sendo criacao."
    ))
    
    elementos.append(Paragraph("HABILIDADES CANONICAS", estilos['SubtituloSecao']))
    
    habilidades_salocin = [
        ("Vensalocin", "Habilidade exclusiva e unica de Salocin. O Olho da Soberania Eterna. Nao possui fraqueza ou limite estabelecidos. Criado pelo proprio Salocin 1 em uma linha temporal futura e transmitido ao eu do passado."),
        ("Adaptacao Evolutiva", "Forma tardia e maxima de adaptacao de Salocin, desperta aos 46 anos. Capaz de lidar com qualquer regra, situacao ou impossibilidade. Distinta e separada da Adaptacao Corporal Perfeita de Vanastria."),
        ("Convocacao de Civilizacoes Futuras", "Habilidade original de Salocin 1 — capacidade de convocar civilizacoes futuras e usar suas tecnologias. Base a partir da qual o Vensalocin foi criado."),
        ("Kit Primordial", "Poderes originais nao-Vensalocin que Salocin dividiu em oito seres chamados Primordiais. Cada um pode apagar um universo com um simples gesto."),
    ]
    
    for nome, desc in habilidades_salocin:
        elementos.append(Paragraph(
            f'<font name="DejaVuSans-Bold" color="#C9A84C">» {nome}:</font> {desc}',
            estilos['FichaItem']
        ))
    
    elementos.append(Paragraph("PROPOSTA VISUAL PARA O CURTA", estilos['SubtituloSecao']))
    
    elementos.append(nota_info(
        "As caracteristicas visuais abaixo sao PROPOSTAS para esta producao cinematografica. "
        "Nao substituem a descricao canonica. Sao orientacoes de design para o Framia."
    ))
    
    proposta_visual_salocin = [
        ("Genero", "Homem jovem-adulto"),
        ("Corpo", "Atletico e proporcional"),
        ("Cabelos", "Negros, lisos, de comprimento medio"),
        ("Rosto", "Tracos faciais definidos"),
        ("Expressao", "Serena, segura e observadora"),
        ("Traje", "Real de combate, predominantemente preto"),
        ("Detalhes do traje", "Dourados e prateados discretos"),
        ("Presenca visual", "Imponente, sem exageros desnecessarios"),
        ("Filosofia de combate", "Controle, precisao, serenidade e autoridade. Nao age como alguem que precisa provar sua superioridade."),
    ]
    
    for label, valor in proposta_visual_salocin:
        elementos.append(Paragraph(
            f'<font name="DejaVuSans-Bold" color="#6B3FA0">{label}:</font> '
            f'<font name="DejaVuSerif" color="#E8E8F0">{valor}</font>',
            estilos['FichaItem']
        ))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 5. O VENSALOCIN
    # ========================================
    
    elementos.append(Paragraph("O VENSALOCIN — IDENTIDADE VISUAL FIXA", estilos['TituloSecao']))
    elementos.append(separador())
    
    if img_exists('03_vensalocin_olho.png'):
        img = redimensionar_img('03_vensalocin_olho.png', 130)
        if img:
            elementos.append(img)
            elementos.append(Spacer(1, 4*mm))
    
    elementos.append(nota_canonica(
        "O Vensalocin precisa manter EXATAMENTE a mesma identidade visual em todas as cenas. "
        "Nao modificar aleatoriamente a estrutura do olho, suas cores ou seus elementos. "
        "Esta e a regra de continuidade mais critica do documento."
    ))
    
    elementos.append(Paragraph(
        "O Vensalocin e a habilidade unica do Salocin. Criado pela propria versao futura do protagonista, "
        "no ciclo em que o Salocin original dominou as civilizacoes futuras e usou esse conhecimento para "
        "construir um olho capaz de reescrever a historia. Por isso o Vensalocin nao e uma bencao aleatoria: "
        "ele e um projeto deliberado do proprio Salocin.",
        estilos['TextoNormal']
    ))
    
    elementos.append(Paragraph("DESCRICAO VISUAL OBRIGATORIA", estilos['SubtituloSecao']))
    
    vensalocin_desc = [
        ("Iris", "Violeta com aparencia galactica — preenchida com estrelas e nebula"),
        ("Nucleo central", "Dourado em formato de lotus (petalas abertas, centro luminoso)"),
        ("Aneis externos", "Concentricos, prateados, pulsantes"),
        ("Esclera", "Percorrida por veios luminosos"),
        ("Simbolos", "Etereos, integrados a aparencia ocular"),
        ("Cor predominante", "Violeta com detalhes dourados e prateados"),
    ]
    
    for label, valor in vensalocin_desc:
        elementos.append(Paragraph(
            f'<font name="DejaVuSans-Bold" color="#C9A84C">» {label}:</font> '
            f'<font name="DejaVuSerif" color="#E8E8F0">{valor}</font>',
            estilos['FichaItem']
        ))
    
    elementos.append(Spacer(1, 4*mm))
    elementos.append(Paragraph(
        "O ambiente deve responder visualmente a manifestacao do Vensalocin. A trilha sonora cresce, "
        "mas Salocin continua sereno. A manifestacao nao e um ataque — e uma revelacao de autoridade.",
        estilos['TextoNormal']
    ))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 6. FICHA DE VANASTRIA
    # ========================================
    
    elementos.append(Paragraph("3. FICHA COMPLETA DE VANASTRIA", estilos['TituloSecao']))
    elementos.append(Paragraph("O DESCENDENTE ADAPTATIVO", estilos['SubtituloSecao']))
    elementos.append(separador())
    
    if img_exists('02_vanastria.png'):
        img = redimensionar_img('02_vanastria.png', 100)
        if img:
            elementos.append(img)
            elementos.append(Spacer(1, 4*mm))
    
    elementos.append(Paragraph("IDENTIDADE CANONICA", estilos['SubtituloSecao']))
    
    elementos.append(Paragraph(
        "Vanastria e filho de Nicolas (sexto filho de Salocin, portador do Olho do Cataclismo Primordial) "
        "e de uma vampira. Idade registrada: 19 anos. E o descendente que incorpora Adaptacao Corporal "
        "Perfeita e analise evolutiva extrema. Herda o perigo do excesso de adaptacao e da mistura de linhagens.",
        estilos['TextoNormal']
    ))
    
    elementos.append(nota_canonica(
        "Nicolas e o portador do Cataclismo Primordial — a habilidade de destruicao absoluta. "
        "Esta habilidade e EXCLUSIVA de Nicolas. Nao atribuir o Cataclismo Primordial a Vanastria. "
        "Nao confundir Adaptação Corporal Perfeita (Vanastria) com Adaptacao Evolutiva (Salocin)."
    ))
    
    elementos.append(Paragraph("HABILIDADE CANONICA", estilos['SubtituloSecao']))
    
    elementos.append(Paragraph(
        '<font name="DejaVuSans-Bold" color="#C9A84C">» Adaptacao Corporal Perfeita:</font> '
        '<font name="DejaVuSerif" color="#E8E8F0">Capacidade de harmonizar o proprio corpo com qualquer condicao. '
        'Torna-se extremamente resistente e mutavel. Possui capacidade extrema de analise evolutiva — '
        'ajusta o proprio corpo as condicoes enfrentadas de forma inteligente e funcional.</font>',
        estilos['FichaItem']
    ))
    
    elementos.append(nota_info(
        "A adaptacao deve ser representada como uma capacidade de ajustar o proprio corpo as condicoes "
        "enfrentadas. Nao confundir com o poder de Salocin ou com o Cataclismo Primordial de Nicolas. "
        "Sua evolucao corporal deve ser visualmente perceptivel, mas coerente: mudancas graduais e "
        "funcionais, nao transformacoes aleatorias apenas para produzir espetaculo."
    ))
    
    elementos.append(Paragraph("PROPOSTA VISUAL PARA O CURTA", estilos['SubtituloSecao']))
    
    elementos.append(nota_info(
        "As caracteristicas visuais abaixo sao PROVISORIAS para esta producao cinematografica. "
        "Nao devem ser tratadas como fatos canonicos."
    ))
    
    proposta_visual_vanastria = [
        ("Idade aparente", "Jovem de aproximadamente 19 anos"),
        ("Corpo", "Atletico"),
        ("Cabelos", "Prateados, de comprimento medio"),
        ("Pele", "Clara"),
        ("Olhos", "Vermelho-vinho (proposta estetica associada a heranca vampirica)"),
        ("Roupa de combate", "Escura e ajustada"),
        ("Detalhes", "Vinho escuro / bordô"),
        ("Personalidade em combate", "Inteligencia, analise, concentracao e capacidade de adaptacao. Nao parece um inimigo irracional."),
    ]
    
    for label, valor in proposta_visual_vanastria:
        elementos.append(Paragraph(
            f'<font name="DejaVuSans-Bold" color="#722F37">{label}:</font> '
            f'<font name="DejaVuSerif" color="#E8E8F0">{valor}</font>',
            estilos['FichaItem']
        ))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 7. REFERENCIAS VISUAIS
    # ========================================
    
    elementos.append(Paragraph("4. REFERENCIAS VISUAIS", estilos['TituloSecao']))
    elementos.append(separador())
    
    elementos.append(Paragraph(
        "As imagens a seguir servem como referencias visuais para a producao. Sao guias de design "
        "para o Framia, nao substituem a fidelidade a descricao canonica.",
        estilos['TextoNormal']
    ))
    
    elementos.append(Spacer(1, 4*mm))
    elementos.append(Paragraph("Cena 1 — Encontro no Campo Dimensional", estilos['SubtituloSecao']))
    if img_exists('cena01_encontro.png'):
        elementos.append(redimensionar_img('cena01_encontro.png', 160))
    
    elementos.append(Spacer(1, 4*mm))
    elementos.append(Paragraph("Cena 2 — O Primeiro Ataque", estilos['SubtituloSecao']))
    if img_exists('cena02_primeiro_ataque.png'):
        elementos.append(redimensionar_img('cena02_primeiro_ataque.png', 160))
    
    elementos.append(Spacer(1, 4*mm))
    elementos.append(Paragraph("Cena 3 — Adaptacao Corporal Perfeita", estilos['SubtituloSecao']))
    if img_exists('cena03_adaptacao.png'):
        elementos.append(redimensionar_img('cena03_adaptacao.png', 160))
    
    elementos.append(PageBreak())
    
    elementos.append(Paragraph("Cena 4 — Manifestacao do Vensalocin", estilos['SubtituloSecao']))
    if img_exists('cena04_vensalocin.png'):
        elementos.append(redimensionar_img('cena04_vensalocin.png', 160))
    
    elementos.append(Spacer(1, 4*mm))
    elementos.append(Paragraph("Cena 5 — A Escalada do Combate", estilos['SubtituloSecao']))
    if img_exists('cena05_escalada.png'):
        elementos.append(redimensionar_img('cena05_escalada.png', 160))
    
    elementos.append(Spacer(1, 4*mm))
    elementos.append(Paragraph("Cena 6 — Neutralizacao do Ataque Final", estilos['SubtituloSecao']))
    if img_exists('cena06_neutralizacao.png'):
        elementos.append(redimensionar_img('cena06_neutralizacao.png', 160))
    
    elementos.append(PageBreak())
    
    elementos.append(Paragraph("Cena 7 — As Palavras do Fundador", estilos['SubtituloSecao']))
    if img_exists('cena07_palavras.png'):
        elementos.append(redimensionar_img('cena07_palavras.png', 160))
    
    elementos.append(Spacer(1, 4*mm))
    elementos.append(Paragraph("Cena 8 — O Encerramento", estilos['SubtituloSecao']))
    if img_exists('cena08_encerramento.png'):
        elementos.append(redimensionar_img('cena08_encerramento.png', 160))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 8. REGRAS DE CONTINUIDADE
    # ========================================
    
    elementos.append(Paragraph("5. REGRAS OBRIGATORIAS DE CONTINUIDADE", estilos['TituloSecao']))
    elementos.append(separador())
    
    regras = [
        "Os rostos dos personagens devem permanecer consistentes em todas as cenas.",
        "Os cabelos, roupas, proporcoes e caracteristicas fisicas nao podem mudar aleatoriamente.",
        "O olho de Salocin deve preservar a aparencia definida para o Vensalocin em todas as cenas.",
        "Nao inventar habilidades adicionais para Vanastria.",
        "Nao atribuir o Cataclismo Primordial a Vanastria — esta habilidade e exclusiva de Nicolas.",
        "Nao confundir Adaptação Corporal Perfeita (Vanastria) com Adaptacao Evolutiva (Salocin).",
        "A coreografia deve ser compreensivel, com movimentos e posicoes coerentes.",
        "Cada ataque precisa ter uma causa e uma consequencia visual clara.",
        "A camera nao deve esconder os movimentos importantes.",
        "A escala cosmica deve ser grandiosa, mas sem transformar a cena em uma sequencia visual confusa.",
        "Salocin deve permanecer controlado e preciso em todos os momentos.",
        "Vanastria deve analisar, reagir e adaptar-se — nao agir por impulso ou furia irracional.",
        "Nao criar poderes, fraquezas ou regras de universo que nao estejam estabelecidos na lore.",
    ]
    
    for i, regra in enumerate(regras, 1):
        elementos.append(Paragraph(
            f'<font name="DejaVuSans-Bold" color="#C9A84C">{i:02d}.</font> {regra}',
            estilos['ListaItem']
        ))
    
    elementos.append(Spacer(1, 6*mm))
    
    elementos.append(nota_canonica(
        "SEPARACAO ENTRE CANONE E FICCAO AUDIOVISUAL: O confronto, seu resultado, as falas e a "
        "coreografia descritos neste documento sao uma PROPOSTA CINEMATOGRAFICA. Nao devem ser "
        "registrados como acontecimentos canonicos da historia. Este e um material de producao "
        "audiovisual, nao uma expansao da lore."
    ))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 9. ROTEIRO COMPLETO
    # ========================================
    
    elementos.append(Paragraph("6. ROTEIRO COMPLETO — OITO CENAS", estilos['TituloSecao']))
    elementos.append(separador())
    
    # --- CENA 1 ---
    elementos.append(Paragraph("CENA 1 — O ENCONTRO NO CAMPO DIMENSIONAL", estilos['SubtituloCena']))
    elementos.append(Paragraph("<i>Duracao estimada: 10 a 15 segundos</i>", estilos['TextoItalico']))
    
    if img_exists('cena01_encontro.png'):
        elementos.append(redimensionar_img('cena01_encontro.png', 160))
        elementos.append(Spacer(1, 3*mm))
    
    roteiro_c1 = (
        "Um campo dimensional se estende infinitamente. O ambiente parece existir entre universos, "
        "com fragmentos de estruturas cosicas, estrelas distantes e particulas luminosas suspensas.\n\n"
        "A camera percorre lentamente o cenario.\n\n"
        "Salocin aparece de costas, imovel, com o traje escuro movimentando-se levemente pela energia ambiente.\n\n"
        "Do outro lado, Vanastria observa seu adversario.\n\n"
        "A camera alterna entre os dois personagens e termina em um enquadramento frontal de ambos.\n\n"
        "<b>Atmosfera:</b> silencio, expectativa e tensao.\n"
        "<b>Som:</b> coral distante e cordas graves."
    )
    elementos.append(Paragraph(roteiro_c1, estilos['TextoNormal']))
    elementos.append(Spacer(1, 5*mm))
    
    # --- CENA 2 ---
    elementos.append(Paragraph("CENA 2 — O PRIMEIRO ATAQUE", estilos['SubtituloCena']))
    elementos.append(Paragraph("<i>Duracao estimada: 10 a 15 segundos</i>", estilos['TextoItalico']))
    
    if img_exists('cena02_primeiro_ataque.png'):
        elementos.append(redimensionar_img('cena02_primeiro_ataque.png', 160))
        elementos.append(Spacer(1, 3*mm))
    
    roteiro_c2 = (
        "Vanastria inicia o combate.\n\n"
        "Ele avanca em velocidade extrema, reduzindo rapidamente a distancia entre os dois.\n\n"
        "A camera acompanha o deslocamento lateralmente. O movimento deve ser rapido, mas perfeitamente legivel.\n\n"
        "Vanastria desfere uma sequencia de ataques fisicos.\n\n"
        "Salocin desvia dos movimentos com o minimo de deslocamento corporal possivel.\n\n"
        "Nao deve parecer que Salocin esta lutando com dificuldade. Sua postura permanece estavel.\n\n"
        "<b>Som:</b> impactos secos, deslocamento de ar e percussao crescente."
    )
    elementos.append(Paragraph(roteiro_c2, estilos['TextoNormal']))
    elementos.append(Spacer(1, 5*mm))
    
    # --- CENA 3 ---
    elementos.append(Paragraph("CENA 3 — ADAPTACAO CORPORAL PERFEITA", estilos['SubtituloCena']))
    elementos.append(Paragraph("<i>Duracao estimada: 10 a 15 segundos</i>", estilos['TextoItalico']))
    
    if img_exists('cena03_adaptacao.png'):
        elementos.append(redimensionar_img('cena03_adaptacao.png', 160))
        elementos.append(Spacer(1, 3*mm))
    
    roteiro_c3 = (
        "Vanastria percebe que os ataques iniciais nao produziram o resultado esperado.\n\n"
        "Ele comeca a adaptar o proprio corpo as condicoes do combate.\n\n"
        "Mostrar alteracoes corporais sutis e funcionais: postura, distribuicao muscular, resistencia e resposta fisica.\n\n"
        "A adaptacao deve parecer uma resposta inteligente ao ambiente e aos ataques recebidos.\n\n"
        "A camera aproxima-se dos olhos de Vanastria, demonstrando sua concentracao e analise.\n\n"
        "Salocin observa sem demonstrar surpresa.\n\n"
        "<b>Som:</b> pulsacao grave e efeitos organicos discretos."
    )
    elementos.append(Paragraph(roteiro_c3, estilos['TextoNormal']))
    elementos.append(Spacer(1, 5*mm))
    
    # --- CENA 4 ---
    elementos.append(Paragraph("CENA 4 — A MANIFESTACAO DO VENSALOCIN", estilos['SubtituloCena']))
    elementos.append(Paragraph("<i>Duracao estimada: 10 a 15 segundos</i>", estilos['TextoItalico']))
    
    if img_exists('cena04_vensalocin.png'):
        elementos.append(redimensionar_img('cena04_vensalocin.png', 160))
        elementos.append(Spacer(1, 3*mm))
    
    roteiro_c4 = (
        "Salocin finalmente manifesta o Vensalocin.\n\n"
        "A camera aproxima-se lentamente de seu olho.\n\n"
        "A iris violeta revela uma aparencia galactica. No centro, o nucleo dourado em formato de lotus. "
        "Ao redor, os aneis concentricos prateados pulsantes. Veios luminosos percorrem a esclera, "
        "acompanhados pelos simbolos etereos.\n\n"
        "O ambiente responde visualmente a manifestacao.\n\n"
        "<b>ATENCAO:</b> Nao representar o Vensalocin como um olho generico. Reproduzir fielmente a identidade visual estabelecida.\n\n"
        "A trilha sonora cresce, mas Salocin continua sereno.\n\n"
        "<b>Som:</b> expansao cosmica, vibraoes dimensionais, coral ascendente."
    )
    elementos.append(Paragraph(roteiro_c4, estilos['TextoNormal']))
    elementos.append(Spacer(1, 5*mm))
    
    elementos.append(PageBreak())
    
    # --- CENA 5 ---
    elementos.append(Paragraph("CENA 5 — A ESCALADA DO COMBATE", estilos['SubtituloCena']))
    elementos.append(Paragraph("<i>Duracao estimada: 15 a 20 segundos</i>", estilos['TextoItalico']))
    
    if img_exists('cena05_escalada.png'):
        elementos.append(redimensionar_img('cena05_escalada.png', 160))
        elementos.append(Spacer(1, 3*mm))
    
    roteiro_c5 = (
        "Vanastria intensifica seus movimentos e adapta o corpo para responder ao combate.\n\n"
        "A luta passa a ocorrer em diferentes posicoes do campo dimensional.\n\n"
        "Mostrar sequencias curtas de ataques, esquivas, deslocamentos e impactos.\n\n"
        "Vanastria demonstra capacidade de analise e adaptacao. Salocin responde com movimentos economicos e precisos.\n\n"
        "A camera alterna entre planos abertos, que mostram a escala do cenario, e planos proximos, que mostram os detalhes da luta.\n\n"
        "Os efeitos visuais devem reforcar a forca dos movimentos sem esconder os personagens.\n\n"
        "<b>Som:</b> percussao intensa, deslocamentos de ar, impacto cosmico."
    )
    elementos.append(Paragraph(roteiro_c5, estilos['TextoNormal']))
    elementos.append(Spacer(1, 5*mm))
    
    # --- CENA 6 ---
    elementos.append(Paragraph("CENA 6 — A NEUTRALIZACAO DO ATAQUE FINAL", estilos['SubtituloCena']))
    elementos.append(Paragraph("<i>Duracao estimada: 10 a 15 segundos</i>", estilos['TextoItalico']))
    
    if img_exists('cena06_neutralizacao.png'):
        elementos.append(redimensionar_img('cena06_neutralizacao.png', 160))
        elementos.append(Spacer(1, 3*mm))
    
    roteiro_c6 = (
        "Vanastria concentra sua resposta em um ultimo ataque.\n\n"
        "A camera acompanha sua aproximacao e mostra a intensidade do movimento.\n\n"
        "Salocin permanece imovel por um breve instante.\n\n"
        "No momento decisivo, Salocin executa uma acao precisa e neutraliza o ataque.\n\n"
        "A neutralizacao deve ser visualmente clara. Nao usar uma explosao generica que esconda o que aconteceu.\n\n"
        "O impacto termina com uma pausa dramatica.\n\n"
        "A trilha sonora e interrompida por um instante.\n\n"
        "<b>Som:</b> silencio dramatico, depois ressonancia grave descendente."
    )
    elementos.append(Paragraph(roteiro_c6, estilos['TextoNormal']))
    elementos.append(Spacer(1, 5*mm))
    
    # --- CENA 7 ---
    elementos.append(Paragraph("CENA 7 — AS PALAVRAS DO FUNDADOR", estilos['SubtituloCena']))
    elementos.append(Paragraph("<i>Duracao estimada: 10 a 15 segundos</i>", estilos['TextoItalico']))
    
    if img_exists('cena07_palavras.png'):
        elementos.append(redimensionar_img('cena07_palavras.png', 160))
        elementos.append(Spacer(1, 3*mm))
    
    elementos.append(Paragraph(
        "A camera aproxima-se de Salocin. Ele olha para Vanastria com serenidade, sem desprezo ou raiva.",
        estilos['TextoNormal']
    ))
    
    elementos.append(Paragraph(
        '<font name="DejaVuSerif" color="#C9A84C" size="13"><b>Salocin diz:</b></font>',
        estilos['FichaItem']
    ))
    
    elementos.append(Paragraph(
        '<font name="DejaVuSerif" color="#E8E8F0" size="12"><i>"Adaptacao nao e o fim da evolucao. '
        'E poder nao e o mesmo que soberania."</i></font>',
        estilos['FichaItem']
    ))
    
    elementos.append(Paragraph(
        '<font name="DejaVuSerif" color="#B0B0C0">Pausa breve.</font>',
        estilos['TextoItalico']
    ))
    
    elementos.append(Paragraph(
        '<font name="DejaVuSerif" color="#C9A84C" size="13"><b>Salocin diz:</b></font>',
        estilos['FichaItem']
    ))
    
    elementos.append(Paragraph(
        '<font name="DejaVuSerif" color="#E8E8F0" size="12"><i>"Continue evoluindo."</i></font>',
        estilos['FichaItem']
    ))
    
    elementos.append(Spacer(1, 3*mm))
    
    elementos.append(Paragraph(
        "A fala deve ser transmitida com voz firme, baixa e controlada. A intencao nao e humilhar "
        "Vanastria, mas demonstrar a diferenca entre evolucao e soberania.",
        estilos['TextoNormal']
    ))
    
    elementos.append(Paragraph(
        "A trilha retorna de forma gradual.",
        estilos['TextoNormal']
    ))
    elementos.append(Spacer(1, 5*mm))
    
    # --- CENA 8 ---
    elementos.append(Paragraph("CENA 8 — O ENCERRAMENTO", estilos['SubtituloCena']))
    elementos.append(Paragraph("<i>Duracao estimada: 10 a 15 segundos</i>", estilos['TextoItalico']))
    
    if img_exists('cena08_encerramento.png'):
        elementos.append(redimensionar_img('cena08_encerramento.png', 160))
        elementos.append(Spacer(1, 3*mm))
    
    roteiro_c8 = (
        "Os dois personagens permanecem no campo dimensional.\n\n"
        "Vanastria observa Salocin. Salocin mantem a postura serena.\n\n"
        "A camera se afasta lentamente, revelando a imensao do ambiente cosmico.\n\n"
        "A imagem termina com o titulo:\n\n"
        "<b>O OLHO DA SOBERANIA ETERNA</b><br/>"
        "SALOCIN VS. VANASTRIA<br/>"
        "O DESAFIO DO FUNDADOR\n\n"
        "Encerrar com a trilha orquestral e coral em seu ponto mais grandioso."
    )
    elementos.append(Paragraph(roteiro_c8, estilos['TextoNormal']))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 10. DIRECAO DE CAMERA E ANIMACAO
    # ========================================
    
    elementos.append(Paragraph("7. DIRECAO DE CAMERA E ANIMACAO", estilos['TituloSecao']))
    elementos.append(separador())
    
    elementos.append(Paragraph(
        "Linguagem cinematografica de anime a ser utilizada:",
        estilos['TextoNormal']
    ))
    
    camera_direcao = [
        "<b>Planos gerais</b> para estabelecer a escala dimensional e a imensao do campo cosmico.",
        "<b>Close-ups</b> para expressoes e detalhes dos olhos — especialmente o Vensalocin.",
        "<b>Travellings</b> para acompanhar deslocamentos laterais dos personagens.",
        "<b>Camera lenta</b> apenas nos momentos de maior impacto (manifestacao do Vensalocin, neutralizacao final).",
        "<b>Movimentos laterais</b> para tornar a coreografia legivel.",
        "<b>Enquadramentos estaveis</b> nos dialogos — especialmente na Cena 7.",
        "<b>Transicoes suaves</b> entre as cenas, mantendo o fluxo narrativo.",
    ]
    
    for item in camera_direcao:
        elementos.append(Paragraph(f"» {item}", estilos['ListaItem']))
    
    elementos.append(Spacer(1, 4*mm))
    
    elementos.append(Paragraph("<b>EVITAR:</b>", estilos['TextoNormalClaro']))
    
    evitar = [
        "Cortes aleatorios que quebrem a legibilidade da coreografia.",
        "Movimentos de camera impossiveis de acompanhar.",
        "Personagens duplicados ou deformacoes faciais.",
        "Mudancas de roupa entre cenas.",
        "Explosoes genericas que escondam a acao importante.",
        "Transformacoes aleatorias de Vanastria sem funcao narrativa.",
    ]
    
    for item in evitar:
        elementos.append(Paragraph(f"» {item}", estilos['ListaItem']))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 11. DIRECAO DE AUDIO
    # ========================================
    
    elementos.append(Paragraph("8. DIRECAO DE AUDIO", estilos['TituloSecao']))
    elementos.append(separador())
    
    elementos.append(Paragraph("TRILHA SONORA", estilos['SubtituloSecao']))
    elementos.append(Paragraph(
        "Orquestral com coral cinematografico. A musica deve comecar de maneira misteriosa, "
        "crescer durante o combate, atingir seu apice na manifestacao do Vensalocin e terminar "
        "de maneira grandiosa.",
        estilos['TextoNormal']
    ))
    
    elementos.append(Paragraph("PROGRESSAO MUSICAL POR CENA", estilos['SubtituloSecao']))
    
    progressao = [
        ("Cena 1", "Coral distante e cordas graves — misterio e tensao."),
        ("Cena 2", "Percussao crescente — entrada da acao."),
        ("Cena 3", "Pulsacao grave e efeitos organicos discretos — transformacao interna."),
        ("Cena 4", "Expansao cosmica, vibracoes dimensionais, coral ascendente — revelacao do Vensalocin."),
        ("Cena 5", "Percussao intensa, deslocamentos de ar, impacto cosmico — escalada do combate."),
        ("Cena 6", "Silencio dramatico, depois ressonancia grave descendente — neutralizacao."),
        ("Cena 7", "Retorno gradual da trilha — momento de reflexao."),
        ("Cena 8", "Orquestra e coral no ponto mais grandioso — encerramento epico."),
    ]
    
    for cena, desc in progressao:
        elementos.append(Paragraph(
            f'<font name="DejaVuSans-Bold" color="#C9A84C">{cena}:</font> {desc}',
            estilos['FichaItem']
        ))
    
    elementos.append(Spacer(1, 4*mm))
    elementos.append(Paragraph("EFEITOS SONOROS", estilos['SubtituloSecao']))
    
    efeitos = [
        "Deslocamento de ar — movimentos rapidos e ataques.",
        "Impactos fisicos — contato entre os combatentes.",
        "Vibracoes dimensionais — manifestacao do Vensalocin e energia cosmica.",
        "Energia cosmica — ambiente dimensional reativo.",
        "Silencio dramatico — nos momentos decisivos (Cena 6 e inicio da Cena 7).",
    ]
    
    for item in efeitos:
        elementos.append(Paragraph(f"» {item}", estilos['ListaItem']))
    
    elementos.append(Spacer(1, 4*mm))
    elementos.append(Paragraph("DIALOGOS", estilos['SubtituloSecao']))
    elementos.append(Paragraph(
        "As falas devem estar em portugues brasileiro, com boa articulacao e sincronizacao labial. "
        "Voz de Salocin: firme, baixa e controlada — transmite autoridade sem arrogancia.",
        estilos['TextoNormal']
    ))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 12. PROMPT-MESTRE
    # ========================================
    
    elementos.append(Paragraph("9. PROMPT-MESTRE EM INGLES PARA O FRAMIA", estilos['TituloSecao']))
    elementos.append(separador())
    
    elementos.append(nota_info(
        "Este prompt deve ser copiado integralmente e colado no Framia como instrucao principal "
        "para a geracao do curta. Ele contem todas as especificacoes de design, continuidade e narrativa."
    ))
    
    prompt_mestre = (
        "Create a 90-120 second cinematic anime battle sequence in 16:9 widescreen, 4K visual quality, 24 FPS.\n\n"
        "Title: THE ETERNAL SOVEREIGNTY EYE - SALOCIN VS VANASTRIA: THE FOUNDER'S CHALLENGE.\n\n"
        "Two characters meet in an infinite cosmic dimensional battlefield.\n\n"
        "SALOCIN is a calm, sovereign, young-adult male warrior with medium-length straight black hair, "
        "an athletic build, defined facial features and a refined black royal combat outfit with subtle "
        "gold and silver details.\n\n"
        "His unique eye, VENSALOCIN, must always retain the same design: a galaxy-like violet iris, "
        "a golden lotus-shaped central core, pulsating concentric silver rings, luminous veins across "
        "the sclera and ethereal symbols.\n\n"
        "VANASTRIA is a 19-year-old male descendant with an athletic build. His visual design is "
        "provisional: medium silver hair, pale skin, wine-red eyes and a dark fitted combat outfit "
        "with deep burgundy details.\n\n"
        "Vanastria possesses Perfect Bodily Adaptation and extreme evolutionary analysis. Show him "
        "intelligently adapting his body to the conditions of combat. Do not invent unrelated supernatural abilities.\n\n"
        "The battle begins with Vanastria launching a rapid physical assault. Salocin calmly evades "
        "with minimal movement. Vanastria adapts, analyzes and intensifies his attacks. Salocin "
        "eventually manifests Vensalocin, revealing its detailed and consistent cosmic eye design.\n\n"
        "The battle escalates through clear, readable choreography. Vanastria launches a final attack, "
        "which Salocin precisely neutralizes.\n\n"
        "Salocin then says in Brazilian Portuguese:\n"
        "\"Adaptacao nao e o fim da evolucao. E poder nao e o mesmo que soberania.\"\n"
        "After a brief pause:\n"
        "\"Continue evoluindo.\"\n\n"
        "End with both characters standing in the cosmic battlefield as the camera pulls away and reveals the title.\n\n"
        "STYLE: high-end Japanese cinematic anime, detailed character animation, consistent faces and "
        "costumes, dramatic lighting, fluid combat choreography, cosmic environments, carefully controlled "
        "visual effects, orchestral and choral soundtrack.\n\n"
        "STRICT CONTINUITY: preserve both characters' appearance in every shot. Never redesign Vensalocin. "
        "Do not invent new powers. Do not change character proportions, clothing, hairstyles or facial "
        "features between scenes."
    )
    
    elementos.append(Paragraph(prompt_mestre, estilos['PromptBox']))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 13. PROMPTS INDIVIDUAIS
    # ========================================
    
    elementos.append(Paragraph("10. PROMPTS INDIVIDUAIS DE CADA CENA", estilos['TituloSecao']))
    elementos.append(separador())
    
    elementos.append(nota_info(
        "Cada prompt abaixo pode ser utilizado separadamente no Framia para gerar cenas individuais. "
        "Sao otimizados para manter continuidade visual entre si."
    ))
    
    prompts_cenas = [
        ("CENA 1 - O ENCONTRO NO CAMPO DIMENSIONAL",
         "Cinematic anime wide shot 16:9, 4K, 24FPS. Infinite cosmic dimensional battlefield between universes, floating fragments of cosmic structures, distant stars and suspended luminous particles. Young male warrior with medium-length straight black hair in refined black royal combat outfit with subtle gold and silver details stands still with his back to camera on the left. Young male warrior with medium-length silver hair in dark fitted combat outfit with deep burgundy details observes from the right. Camera slowly pans the scene, then alternates between both characters ending on a frontal wide shot of both. Silent tension, violet and gold ambient light. Style: high-end Japanese cinematic anime. Maintain consistent character design throughout."),
        
        ("CENA 2 - O PRIMEIRO ATAQUE",
         "Cinematic anime action shot 16:9, 4K, 24FPS. Silver-haired young warrior with wine-red eyes in dark burgundy combat outfit lunges at extreme speed toward calm black-haired warrior in black royal outfit. Lateral tracking shot follows the rapid movement - fast but perfectly readable. Silver-haired warrior delivers a sequence of physical strikes. Black-haired warrior evades with minimal body movement, maintaining stable posture throughout. No impression of struggle. Cosmic dimensional background. Impact effects: dry hits, air displacement. Style: high-end Japanese cinematic anime. Characters must match their established designs exactly."),
        
        ("CENA 3 - ADAPTACAO CORPORAL PERFEITA",
         "Cinematic anime close-up and medium shots 16:9, 4K, 24FPS. Silver-haired young warrior with wine-red eyes concentrates and analyzes the combat conditions. Show subtle, functional bodily adaptations: posture adjustment, muscle redistribution, enhanced physical response. These changes must appear intelligent and gradual, not random transformations. Camera pushes in on his eyes showing concentration and analysis. Black-haired calm warrior watches from background without surprise. Organic energy lines subtly visible on skin. Deep red and violet particles in cosmic field. Style: high-end Japanese cinematic anime. Maintain established character designs."),
        
        ("CENA 4 - A MANIFESTACAO DO VENSALOCIN",
         "Cinematic anime extreme close-up 16:9, 4K, 24FPS. Slow dramatic push-in on the eye of calm black-haired warrior manifesting VENSALOCIN. The eye MUST have: galaxy-like violet iris filled with stars and nebula, golden lotus-shaped central core in pupil, pulsating concentric silver rings around iris, luminous veins across white sclera, ethereal glowing symbols integrated in the eye. Violet cosmic energy radiates outward. Environment reacts with light waves. The warrior maintains a serene, sovereign expression. Epic lighting. This eye design MUST be consistent with all other scenes. Do NOT use a generic eye. Style: high-end Japanese cinematic anime, ultra detailed."),
        
        ("CENA 5 - A ESCALADA DO COMBATE",
         "Cinematic anime battle sequence 16:9, 4K, 24FPS. Epic escalation in infinite cosmic dimensional field. Silver-haired warrior intensifies movements, adapting his body with visible functional changes. Fight occurs at different positions of the dimensional field. Show short sequences of attacks, evasions, displacements and impacts. Silver-haired warrior demonstrates analysis and adaptation. Black-haired warrior responds with economical and precise movements. Camera alternates between wide shots showing cosmic scale and close-ups showing combat detail. Visual effects reinforce impact without hiding characters. Violet, gold and burgundy light. Style: high-end Japanese cinematic anime. Maintain consistent character designs throughout."),
        
        ("CENA 6 - A NEUTRALIZACAO DO ATAQUE FINAL",
         "Cinematic anime decisive moment 16:9, 4K, 24FPS. Silver-haired warrior launches final concentrated attack rushing forward with maximum intensity. Camera follows his approach showing the full force of the movement. Black-haired calm warrior stands still for a brief instant. At the decisive moment, he executes one precise neutralizing action. The neutralization must be VISUALLY CLEAR - no generic explosion hiding what happened. Show exactly what happens. Impact ends with a dramatic pause. Music cuts for one instant. Cosmic battlefield background. Style: high-end Japanese cinematic anime. Maintain consistent character designs."),
        
        ("CENA 7 - AS PALAVRAS DO FUNDADOR",
         "Cinematic anime intimate dialogue shot 16:9, 4K, 24FPS. Close-up of calm black-haired young warrior in black royal outfit with gold and silver details. He looks serenely at his opponent off-camera. Firm, controlled expression without contempt or anger. He speaks in Brazilian Portuguese with firm, low, controlled voice. Subtle violet cosmic light on his face. Silver-haired warrior softly out of focus in foreground. Stable framing. This is a moment of wisdom, not humiliation. The difference between evolution and sovereignty is conveyed through presence, not words alone. Style: high-end Japanese cinematic anime. Maintain established character design."),
        
        ("CENA 8 - O ENCERRAMENTO",
         "Cinematic anime epic wide shot 16:9, 4K, 24FPS. Final scene. Two young warriors standing far apart in infinite cosmic dimensional field. Black-haired calm sovereign warrior on left in black royal outfit. Silver-haired adaptive warrior observing on right in dark burgundy outfit. Camera slowly pulls far away revealing immense starfield, floating cosmic ruins and distant galaxies. Grand violet, gold and burgundy nebula light. Majestic ending composition with space at top for title text: THE ETERNAL SOVEREIGNTY EYE / SALOCIN VS VANASTRIA / THE FOUNDER'S CHALLENGE. Orchestral and choral soundtrack at its most grandiose. Style: high-end Japanese cinematic anime. Maintain consistent character designs."),
    ]
    
    for titulo, prompt in prompts_cenas:
        elementos.append(Paragraph(titulo, estilos['SubtituloSecao']))
        elementos.append(Paragraph(prompt, estilos['PromptBox']))
        elementos.append(Spacer(1, 3*mm))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 14. NOTAS CANONICAS E PROVISORIAS
    # ========================================
    
    elementos.append(Paragraph("11. NOTAS SOBRE ELEMENTOS CANONICOS E PROVISORIOS", estilos['TituloSecao']))
    elementos.append(separador())
    
    elementos.append(Paragraph("ELEMENTOS CANONICOS (fixados na lore)", estilos['SubtituloSecao']))
    
    canonicos = [
        "Salocin e o primeiro portador e criador do Vensalocin.",
        "Vensalocin: iris violeta galactica, nucleo dourado em formato de lotus, aneis prateados pulsantes, veios luminosos, simbolos etereos.",
        "Vanastria e filho de Nicolas e de uma vampira.",
        "Vanastria possui Adaptacao Corporal Perfeita e analise evolutiva.",
        "Nicolas e portador do Cataclismo Primordial (destruicao absoluta).",
        "Salocin possui Adaptacao Evolutiva (desperta aos 46 anos).",
        "A fe cristã de Salocin e parte estrutural do personagem.",
        "Deus esta acima de tudo — Salocin e criatura, nao divindade.",
        "A linhagem Solaris cresce mais forte a cada geracao, mas obedece a lei de origem.",
        "O Vensalocin dos descendentes nao afeta ancestrais salvo permissao de Salocin.",
    ]
    
    for item in canonicos:
        elementos.append(Paragraph(f"» {item}", estilos['ListaItem']))
    
    elementos.append(Spacer(1, 5*mm))
    elementos.append(Paragraph("ELEMENTOS PROVISORIOS (propostas visuais para o curta)", estilos['SubtituloSecao']))
    
    elementos.append(nota_info(
        "Os itens abaixo sao propostas de design para esta producao cinematografica. Nao sao "
        "fatos canonicos e podem ser ajustados sem afetar a lore."
    ))
    
    provisorios = [
        "Aparencia fisica de Salocin no curta: homem jovem-adulto, cabelos negros lisos de comprimento medio, traje preto real com detalhes dourados e prateados.",
        "Aparencia fisica de Vanastria no curta: jovem de 19 anos, cabelos prateados de comprimento medio, pele clara, olhos vermelho-vinho, roupa de combate escura com detalhes em vinho escuro.",
        "A coreografia especifica da luta descrita no roteiro.",
        "As falas exatas de Salocin na Cena 7.",
        "O resultado do confronto (neutralizacao por Salocin).",
        "A duracao exata de cada cena.",
    ]
    
    for item in provisorios:
        elementos.append(Paragraph(f"» {item}", estilos['ListaItem']))
    
    elementos.append(Spacer(1, 5*mm))
    elementos.append(Paragraph("SEPARACAO CANONE / PROPOSTA AUDIOVISUAL", estilos['SubtituloSecao']))
    
    elementos.append(Paragraph(
        "Este documento e um material de PRODUCAO AUDIOVISUAL. O confronto, seu resultado, as falas "
        "e a coreografia sao uma proposta cinematografica para o Framia. Nao devem ser registrados "
        "como acontecimentos canonicos da historia. A lore oficial permanece nos documentos da "
        "Story Bible e nos Diarios de Salocin.",
        estilos['TextoNormal']
    ))
    
    elementos.append(PageBreak())
    
    # ========================================
    # 15. CHECKLIST DE QUALIDADE
    # ========================================
    
    elementos.append(Paragraph("12. CHECKLIST DE CONTROLE DE QUALIDADE", estilos['TituloSecao']))
    elementos.append(separador())
    
    elementos.append(Paragraph(
        "Antes de utilizar os prompts no Framia ou de aprovar o resultado final, verificar cada item abaixo:",
        estilos['TextoNormal']
    ))
    
    checklist = [
        ("1.", "As oito cenas estao presentes e completas?"),
        ("2.", "Todas as falas estao corretas em portugues brasileiro?"),
        ("3.", "A aparencia do Vensalocin esta fiel a descricao (iris violeta galactica, lotus dourado, aneis prateados, veios luminosos, simbolos etereos)?"),
        ("4.", "A Adaptacao Corporal Perfeita nao foi confundida com outras habilidades (Cataclismo Primordial, Adaptacao Evolutiva)?"),
        ("5.", "As propostas visuais estao identificadas como PROVISORIAS (nao canonicas)?"),
        ("6.", "O roteiro nao foi apresentado como acontecimento canonico?"),
        ("7.", "Os prompts individuais podem ser utilizados separadamente no Framia?"),
        ("8.", "Os rostos dos personagens permanecem consistentes em todas as cenas?"),
        ("9.", "Cabelos, roupas, proporcoes e caracteristicas fisicas nao mudam entre cenas?"),
        ("10.", "A coreografia e compreensivel, com movimentos e posicoes coerentes?"),
        ("11.", "Cada ataque tem causa e consequencia visual clara?"),
        ("12.", "A camera nao esconde movimentos importantes?"),
        ("13.", "Salocin permanece controlado e preciso (nao impulsivo ou arrogante)?"),
        ("14.", "Vanastria demonstra inteligencia, analise e adaptacao (nao furia irracional)?"),
        ("15.", "Nenhum poder, fraqueza ou regra de universo foi inventado alem do estabelecido?"),
        ("16.", "A escala cosmica e grandiosa sem tornar a cena confusa?"),
        ("17.", "O documento esta completo, legivel e organizado?"),
    ]
    
    for num, item in checklist:
        elementos.append(Paragraph(
            f'<font name="DejaVuSans" color="#6B3FA0">☐ {num}</font> {item}',
            estilos['CheckItem']
        ))
    
    elementos.append(Spacer(1, 8*mm))
    elementos.append(separador_dourado())
    elementos.append(Spacer(1, 4*mm))
    
    elementos.append(Paragraph(
        "FIM DO DOCUMENTO DE PRODUCAO<br/><br/>"
        "O Olho da Soberania Eterna — Salocin vs. Vanastria: O Desafio do Fundador<br/>"
        "Versao 1.0 | Dezembro de 2026<br/>"
        "Documento preparado para uso na plataforma Framia (framia.converge.ai)",
        estilos['Rodape']
    ))
    
    return elementos

# ============================================================
# GERACAO DO PDF
# ============================================================

def main():
    print("Gerando PDF de producao audiovisual...")
    print(f"Assets: {ASSETS}")
    print(f"Output: {OUTPUT}")
    
    doc = SimpleDocTemplate(
        OUTPUT,
        pagesize=A4,
        leftMargin=MARGIN_L,
        rightMargin=MARGIN_R,
        topMargin=MARGIN_T,
        bottomMargin=MARGIN_B,
        title="O Olho da Soberania Eterna - Documento de Producao",
        author="Producao Audiovisual - Salocin vs. Vanastria",
        subject="Documento de producao para curta-metragem de anime cinematografico",
    )
    
    elementos = montar_documento()
    
    doc.build(
        elementos,
        onFirstPage=capa_header_footer,
        onLaterPages=header_footer,
    )
    
    print(f"PDF gerado com sucesso: {OUTPUT}")
    print(f"Tamanho: {os.path.getsize(OUTPUT) / 1024 / 1024:.1f} MB")

if __name__ == "__main__":
    main()
