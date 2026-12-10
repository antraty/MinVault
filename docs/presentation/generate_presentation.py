#!/usr/bin/env python3
"""Build the French MinVault tutorial presentation from repository assets."""

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
OUTPUT = HERE / "MinVault-tutoriel.pptx"

W, H = 13.333, 7.5
FONT = "Aptos"
MONO = "Aptos Mono"

COLORS = {
    "bg": "0B1422",
    "panel": "132238",
    "panel2": "1A2B42",
    "line": "2D4058",
    "white": "F2F6FC",
    "muted": "A8B8CC",
    "gold": "F3A51F",
    "mint": "69D7B5",
    "blue": "82AFFF",
    "red": "F17878",
    "deep": "08101C",
}


def rgb(value: str) -> RGBColor:
    return RGBColor.from_string(value)


def add_box(slide, x, y, w, h, fill="panel", line=None, radius=True):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
        Inches(x),
        Inches(y),
        Inches(w),
        Inches(h),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(COLORS.get(fill, fill))
    shape.line.color.rgb = rgb(COLORS.get(line, line) if line else COLORS["line"])
    shape.line.width = Pt(0.8)
    return shape


def add_text(
    slide,
    text,
    x,
    y,
    w,
    h,
    size=16,
    color="white",
    bold=False,
    font=FONT,
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP,
    margin=0.05,
):
    shape = slide.shapes.add_textbox(
        Inches(x), Inches(y), Inches(w), Inches(h)
    )
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(margin)
    frame.margin_right = Inches(margin)
    frame.margin_top = Inches(margin)
    frame.margin_bottom = Inches(margin)
    frame.vertical_anchor = valign
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    paragraph.space_before = Pt(0)
    paragraph.space_after = Pt(0)
    run = paragraph.add_run()
    run.text = text
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = rgb(COLORS.get(color, color))
    return shape


def add_bullets(slide, items, x, y, w, h, size=15, color="muted", gap=8):
    shape = slide.shapes.add_textbox(
        Inches(x), Inches(y), Inches(w), Inches(h)
    )
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(0.06)
    frame.margin_right = Inches(0.04)
    frame.margin_top = Inches(0.04)
    frame.margin_bottom = Inches(0.02)
    for index, item in enumerate(items):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.text = f"•  {item}"
        paragraph.space_after = Pt(gap)
        paragraph.line_spacing = 1.05
        for run in paragraph.runs:
            run.font.name = FONT
            run.font.size = Pt(size)
            run.font.color.rgb = rgb(COLORS.get(color, color))
    return shape


def add_label(slide, text, x, y, w, color="gold"):
    add_text(slide, text.upper(), x, y, w, 0.22, size=9, color=color, bold=True)


def add_header(slide, title, subtitle, page, source):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(COLORS["bg"])
    add_text(slide, "MINVAULT  /  TUTORIEL", 0.55, 0.23, 3.3, 0.22,
             size=9, color="gold", bold=True)
    add_text(slide, f"{page:02d}", 12.22, 0.2, 0.55, 0.25,
             size=10, color="muted", align=PP_ALIGN.RIGHT)
    add_text(slide, title, 0.55, 0.69, 12.0, 0.53,
             size=27, color="white", bold=True)
    if subtitle:
        add_text(slide, subtitle, 0.58, 1.24, 11.9, 0.38,
                 size=13, color="muted")
    line = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.55), Inches(7.04), Inches(12.22), Inches(0.012)
    )
    line.fill.solid()
    line.fill.fore_color.rgb = rgb(COLORS["line"])
    line.line.fill.background()
    add_text(slide, source, 0.58, 7.1, 10.9, 0.18,
             size=8, color="muted")
    add_text(slide, "MINVAULT · L2 CLOUD", 10.5, 7.1, 2.25, 0.18,
             size=8, color="muted", align=PP_ALIGN.RIGHT)


def new_slide(prs, title, subtitle, source):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_header(slide, title, subtitle, len(prs.slides), source)
    return slide


def add_card(slide, x, y, w, h, title, body, accent="gold",
             title_size=17, body_size=13):
    add_box(slide, x, y, w, h)
    add_box(slide, x, y, 0.06, h, accent, accent, radius=False)
    add_text(slide, title, x + 0.2, y + 0.19, w - 0.4, 0.43,
             size=title_size, color="white", bold=True)
    add_text(slide, body, x + 0.2, y + 0.69, w - 0.4, h - 0.83,
             size=body_size, color="muted")


def add_number(slide, number, x, y, color="gold"):
    circle = slide.shapes.add_shape(
        MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(0.43), Inches(0.43)
    )
    circle.fill.solid()
    circle.fill.fore_color.rgb = rgb(COLORS[color])
    circle.line.fill.background()
    add_text(slide, str(number), x, y + 0.015, 0.43, 0.3,
             size=12, color="bg", bold=True, align=PP_ALIGN.CENTER,
             valign=MSO_ANCHOR.MIDDLE, margin=0)


def add_image(slide, name, x, y, w, h):
    path = ASSETS / name
    if not path.is_file():
        raise FileNotFoundError(f"Capture du tutoriel manquante : {path}")
    add_box(slide, x - 0.04, y - 0.04, w + 0.08, h + 0.08,
            fill="panel2", line="line")
    slide.shapes.add_picture(str(path), Inches(x), Inches(y),
                             width=Inches(w), height=Inches(h))


def add_code_block(slide, lines, x, y, w, h, size=14):
    add_box(slide, x, y, w, h, fill="deep", line="line")
    add_text(slide, "\n".join(lines), x + 0.16, y + 0.12, w - 0.32,
             h - 0.24, size=size, color="mint", font=MONO)


def build():
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)
    prs.core_properties.title = "MinVault — tutoriel visuel"
    prs.core_properties.subject = (
        "Présentation du stockage objet S3 auto-hébergé MinVault"
    )
    prs.core_properties.author = "MinVault — projet L2 Cloud"
    prs.core_properties.keywords = (
        "MinVault, S3, MinIO, tutoriel, sauvegarde, restauration"
    )

    # 1. Cover
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(COLORS["bg"])
    add_box(slide, 0.72, 0.82, 0.52, 0.52, "gold", "gold")
    add_text(slide, "M", 0.72, 0.86, 0.52, 0.38, size=22,
             color="bg", bold=True, align=PP_ALIGN.CENTER,
             valign=MSO_ANCHOR.MIDDLE, margin=0)
    add_text(slide, "MINVAULT", 1.42, 0.85, 3.1, 0.34,
             size=16, color="white", bold=True)
    add_text(slide, "STOCKAGE OBJET S3\nAUTO-HÉBERGÉ", 0.78, 1.75,
             7.2, 1.55, size=34, color="white", bold=True)
    add_text(slide, "Du premier fichier à la restauration vérifiée",
             0.83, 3.55, 6.7, 0.55, size=19, color="muted")
    add_box(slide, 0.83, 4.42, 2.65, 0.44, "panel2", "line")
    add_text(slide, "TUTORIEL VISUEL  ·  L2 CLOUD", 0.98, 4.54,
             2.4, 0.18, size=9, color="gold", bold=True,
             align=PP_ALIGN.CENTER)
    add_text(slide, "MinIO · Docker Compose · Nginx · restic · Prometheus",
             0.83, 5.2, 7.4, 0.33, size=13, color="muted")
    add_text(slide, "Une plateforme privée pour stocker, protéger et retrouver ses objets.",
             0.83, 5.76, 7.2, 0.62, size=15, color="white")
    # Small architecture motif on the cover.
    add_box(slide, 8.82, 1.57, 3.15, 0.72, "panel2", "line")
    add_text(slide, "CLIENTS  ·  PORTAIL  ·  APPS S3", 9.02, 1.82,
             2.75, 0.2, size=10, color="white", bold=True,
             align=PP_ALIGN.CENTER)
    add_text(slide, "↓ HTTPS", 9.84, 2.43, 1.15, 0.32,
             size=12, color="gold", bold=True, align=PP_ALIGN.CENTER)
    add_box(slide, 8.82, 2.86, 3.15, 0.72, "panel2", "gold")
    add_text(slide, "NGINX  ·  POINT D’ENTRÉE", 9.03, 3.1,
             2.73, 0.2, size=10, color="gold", bold=True,
             align=PP_ALIGN.CENTER)
    add_text(slide, "↓", 10.0, 3.69, 0.8, 0.36,
             size=19, color="mint", bold=True, align=PP_ALIGN.CENTER)
    add_box(slide, 8.82, 4.1, 3.15, 0.94, "panel2", "line")
    add_text(slide, "MINIO × 4", 9.06, 4.31, 2.66, 0.25,
             size=16, color="white", bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, "objets · versionnage · parité", 9.04, 4.66,
             2.7, 0.19, size=10, color="muted", align=PP_ALIGN.CENTER)
    add_text(slide, "↘ sauvegarde vérifiée", 9.25, 5.36,
             2.55, 0.27, size=12, color="mint", bold=True,
             align=PP_ALIGN.CENTER)
    add_text(slide, "Sources : README.md · docs/runbook.md · captures de docs/video/minvault-tutoriel.mp4",
             0.82, 7.03, 10.8, 0.2, size=8, color="muted")
    add_text(slide, "01", 12.2, 7.03, 0.5, 0.2, size=8,
             color="muted", align=PP_ALIGN.RIGHT)

    # 2. Why
    slide = new_slide(
        prs, "Pourquoi un stockage S3 privé ?",
        "Les applications créent des fichiers; il faut les stocker sans perdre le contrôle.",
        "Source : README.md · Présentation et objectifs",
    )
    add_card(slide, 0.68, 2.02, 3.78, 2.55, "Le besoin",
             "Fichiers, médias, journaux et sauvegardes demandent un stockage accessible par API, pas seulement un disque partagé.",
             "blue")
    add_card(slide, 4.77, 2.02, 3.78, 2.55, "Le compromis cloud",
             "Un service public est pratique, mais peut créer des coûts récurrents, une dépendance fournisseur et des contraintes de localisation.",
             "gold")
    add_card(slide, 8.86, 2.02, 3.78, 2.55, "La réponse MinVault",
             "Garder le modèle d’usage S3 sur sa propre infrastructure, avec accès contrôlé, historique et procédure de restauration.",
             "mint")
    add_box(slide, 0.68, 5.05, 11.96, 0.92, "panel2", "line")
    add_text(slide, "À retenir", 0.92, 5.27, 1.45, 0.25,
             size=13, color="gold", bold=True)
    add_text(slide, "Auto-héberger donne davantage de contrôle — et aussi la responsabilité d’exploiter, sauvegarder et protéger la plateforme.",
             2.25, 5.22, 9.95, 0.45, size=15, color="white")

    # 3. Core vocabulary
    slide = new_slide(
        prs, "Le modèle en trois mots",
        "Comprendre le vocabulaire avant d’ouvrir le portail.",
        "Sources : GLOSSARY.md · README.md",
    )
    add_card(slide, 0.68, 2.0, 3.78, 2.48, "Objet",
             "Un fichier accompagné de sa clé et de métadonnées. Exemple : un rapport PDF.",
             "gold", 20, 14)
    add_card(slide, 4.77, 2.0, 3.78, 2.48, "Bucket",
             "Un conteneur logique qui regroupe des objets selon leur usage et leurs règles d’accès.",
             "blue", 20, 14)
    add_card(slide, 8.86, 2.0, 3.78, 2.48, "API S3",
             "Une interface standard pour envoyer, lire et lister des objets depuis un client ou une application.",
             "mint", 20, 14)
    add_box(slide, 0.68, 4.88, 11.96, 1.06, "deep", "line")
    add_text(slide, "EXEMPLE", 0.93, 5.08, 1.15, 0.2,
             size=9, color="gold", bold=True)
    add_text(slide, "documents / rapports / bilan.pdf", 2.1, 5.03,
             6.1, 0.32, size=18, color="white", font=MONO)
    add_text(slide, "bucket  →  clé de l’objet", 8.3, 5.08,
             3.75, 0.22, size=12, color="muted")
    add_text(slide, "S3 est un protocole/API d’objets : ce n’est pas un dossier partagé ni un compte AWS.",
             0.76, 6.16, 11.6, 0.36, size=14, color="muted")

    # 4. What the project does
    slide = new_slide(
        prs, "MinVault : le projet en une phrase",
        "Une pile Cloud composée de services reliés, pas seulement d’un serveur MinIO.",
        "Sources : README.md · § Fonctionnalités et architecture",
    )
    add_text(slide, "Un stockage objet S3 auto-hébergé,\navec protections et parcours de récupération.",
             0.83, 1.88, 8.4, 0.9, size=25, color="white", bold=True)
    add_box(slide, 9.68, 1.86, 2.65, 0.96, "panel2", "gold")
    add_text(slide, "4 nœuds MinIO\n+ services autour", 9.86, 2.03,
             2.27, 0.53, size=15, color="gold", bold=True,
             align=PP_ALIGN.CENTER)
    add_card(slide, 0.68, 3.3, 5.75, 1.22, "STOCKER",
             "API S3, portail web et buckets séparés par usage.", "blue", 15, 12)
    add_card(slide, 6.85, 3.3, 5.75, 1.22, "CONTRÔLER",
             "Nginx/TLS, comptes de service et politiques au moindre privilège.", "gold", 15, 12)
    add_card(slide, 0.68, 4.84, 5.75, 1.22, "RÉCUPÉRER",
             "Versionnage, Object Lock sur le bucket immuable et sauvegarde restic.", "mint", 15, 12)
    add_card(slide, 6.85, 4.84, 5.75, 1.22, "OBSERVER",
             "Événements d’audit, métriques Prometheus et visualisation Grafana.", "blue", 15, 12)

    # 5. Architecture
    slide = new_slide(
        prs, "Architecture : qui parle à qui ?",
        "Les clients entrent par Nginx; les services spécialisés entourent le cluster.",
        "Sources : README.md · §4 · docker-compose.yml · captures du tutoriel",
    )
    add_box(slide, 0.7, 1.92, 2.3, 0.83, "panel2", "line")
    add_text(slide, "CLIENTS", 0.9, 2.09, 1.9, 0.22,
             size=15, color="white", bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, "Portail · mc · SDK S3", 0.84, 2.4, 2.0, 0.18,
             size=9, color="muted", align=PP_ALIGN.CENTER)
    add_text(slide, "→", 3.05, 2.1, 0.65, 0.3,
             size=21, color="gold", bold=True, align=PP_ALIGN.CENTER)
    add_box(slide, 3.72, 1.92, 2.5, 0.83, "panel2", "gold")
    add_text(slide, "NGINX · HTTPS", 3.9, 2.09, 2.14, 0.22,
             size=15, color="gold", bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, "reverse proxy · TLS", 3.88, 2.4, 2.18, 0.18,
             size=9, color="muted", align=PP_ALIGN.CENTER)
    add_text(slide, "→", 6.26, 2.1, 0.65, 0.3,
             size=21, color="gold", bold=True, align=PP_ALIGN.CENTER)
    add_box(slide, 6.95, 1.92, 2.6, 0.83, "panel2", "line")
    add_text(slide, "PORTAIL FASTAPI", 7.12, 2.09, 2.27, 0.22,
             size=14, color="white", bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, "fichiers · versions · liens", 7.08, 2.4, 2.34, 0.18,
             size=9, color="muted", align=PP_ALIGN.CENTER)
    add_text(slide, "↘ API S3", 9.75, 2.1, 1.2, 0.28,
             size=12, color="mint", bold=True, align=PP_ALIGN.CENTER)
    add_box(slide, 10.93, 1.92, 1.7, 0.83, "panel2", "mint")
    add_text(slide, "MINIO S3", 11.08, 2.19, 1.4, 0.22,
             size=13, color="mint", bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, "Web : client → Nginx → FastAPI → MinIO. SDK S3 : client → Nginx → MinIO.",
             0.82, 2.83, 11.7, 0.2, size=9, color="muted",
             align=PP_ALIGN.CENTER)

    add_box(slide, 3.72, 3.18, 5.83, 1.36, "panel", "blue")
    add_text(slide, "CLUSTER MINIO DISTRIBUÉ  ·  ERASURE CODING",
             3.96, 3.35, 5.36, 0.23, size=12, color="blue", bold=True,
             align=PP_ALIGN.CENTER)
    for index in range(4):
        x = 4.02 + index * 1.32
        add_box(slide, x, 3.82, 1.06, 0.47, "panel2", "line")
        add_text(slide, f"minio{index + 1}", x + 0.04, 3.96, 0.98, 0.16,
                 size=10, color="white", bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, "volumes Docker séparés", 5.26, 4.58, 2.7, 0.2,
             size=9, color="muted", align=PP_ALIGN.CENTER)

    add_box(slide, 0.7, 3.18, 2.58, 1.36, "panel", "gold")
    add_text(slide, "PROTECTIONS", 0.9, 3.36, 2.18, 0.23,
             size=12, color="gold", bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, "versionnage\nSSE-S3 · Object Lock", 0.94, 3.78,
             2.12, 0.54, size=12, color="white", align=PP_ALIGN.CENTER)
    add_text(slide, "←", 3.1, 3.68, 0.55, 0.3,
             size=21, color="gold", bold=True, align=PP_ALIGN.CENTER)

    add_box(slide, 9.92, 3.18, 2.7, 1.36, "panel", "mint")
    add_text(slide, "OBSERVABILITÉ", 10.13, 3.36, 2.28, 0.23,
             size=12, color="mint", bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, "Prometheus → Grafana\nrécepteur d’audit interne", 10.12,
             3.78, 2.3, 0.54, size=11, color="white", align=PP_ALIGN.CENTER)
    add_text(slide, "↔ métriques / événements", 9.58, 4.65, 2.65, 0.2,
             size=9, color="muted", align=PP_ALIGN.CENTER)

    add_box(slide, 0.7, 5.05, 8.85, 1.12, "panel2", "line")
    add_text(slide, "SAUVEGARDE PLANIFIÉE", 0.91, 5.23, 2.25, 0.22,
             size=11, color="gold", bold=True)
    add_text(slide, "rclone → staging → restic chiffré/dédupliqué → minio-backup",
             3.15, 5.22, 6.08, 0.27, size=12, color="white")
    add_text(slide, "Miroir non destructif rclone copy → Site B indépendant (à configurer)",
             0.93, 5.67, 8.15, 0.23, size=10, color="muted")
    add_box(slide, 9.92, 5.05, 2.7, 1.12, "panel2", "gold")
    add_text(slide, "SITE B", 10.15, 5.28, 2.24, 0.25,
             size=14, color="gold", bold=True, align=PP_ALIGN.CENTER)
    add_text(slide, "copie réellement hors site", 10.1, 5.68,
             2.35, 0.2, size=10, color="muted", align=PP_ALIGN.CENTER)

    # 6. Request journey
    slide = new_slide(
        prs, "Le trajet d’un fichier",
        "Exemple : envoyer un rapport depuis le portail, puis le retrouver.",
        "Sources : README.md · §5 · api/portal/templates/files.html · docker-compose.yml",
    )
    steps = [
        ("1", "CHOISIR", "Le portail vérifie la session et le bucket autorisé.", "blue"),
        ("2", "TRANSPORTER", "Nginx reçoit la requête HTTPS et la route.", "gold"),
        ("3", "STOCKER", "FastAPI utilise l’API S3; MinIO conserve l’objet.", "mint"),
        ("4", "PROTÉGER", "Versionnage et SSE-S3 s’appliquent aux nouveaux objets.", "blue"),
        ("5", "OBSERVER", "Métriques et événements d’audit alimentent les services internes.", "gold"),
    ]
    x_positions = [0.68, 3.22, 5.76, 8.3, 10.84]
    for index, (number, title, body, accent) in enumerate(steps):
        x = x_positions[index]
        add_box(slide, x, 2.17, 2.18, 2.65, "panel", accent)
        add_number(slide, number, x + 0.18, 2.38, accent)
        add_text(slide, title, x + 0.18, 3.0, 1.82, 0.34,
                 size=14, color=accent, bold=True)
        add_text(slide, body, x + 0.18, 3.5, 1.82, 1.02,
                 size=12, color="muted")
        if index < len(steps) - 1:
            add_text(slide, "›", x + 2.18, 3.1, 0.35, 0.4,
                     size=24, color="gold", bold=True, align=PP_ALIGN.CENTER)
    add_box(slide, 0.7, 5.25, 11.95, 0.75, "panel2", "line")
    add_text(slide, "Le portail ne remplace pas l’API S3 : il fournit une interface web; les applications peuvent utiliser directement un SDK S3.",
             0.95, 5.47, 11.45, 0.3, size=13, color="white")

    # 7. First run
    slide = new_slide(
        prs, "Tutoriel 1/4 · démarrer MinVault",
        "Le chemin le plus court pour une première installation locale.",
        "Sources : README.md · §7–9 · docs/runbook.md · §Prérequis",
    )
    add_box(slide, 0.7, 1.95, 3.45, 4.65, "panel", "blue")
    add_label(slide, "Avant de commencer", 0.96, 2.2, 2.9, "blue")
    add_bullets(slide, [
        "Docker ≥ 24 + Compose v2",
        "OpenSSL et client MinIO mc",
        "4 Go de RAM et 20 Go libres conseillés",
        "Docker doit être démarré",
    ], 0.92, 2.7, 2.95, 2.15, size=14, color="white", gap=13)
    add_text(slide, "Le certificat local est auto-signé : l’avertissement du navigateur est attendu en développement.",
             0.93, 5.34, 2.98, 0.86, size=11, color="muted")

    add_number(slide, 1, 4.55, 2.0, "gold")
    add_text(slide, "Récupérer le dépôt", 5.12, 2.04, 2.35, 0.28,
             size=14, color="white", bold=True)
    add_code_block(slide, ["git clone https://github.com/antraty/MinVault.git",
                           "cd MinVault"], 7.38, 1.92, 5.15, 0.82, 11)
    add_number(slide, 2, 4.55, 3.03, "gold")
    add_text(slide, "Installer et initialiser", 5.12, 3.07, 2.25, 0.28,
             size=14, color="white", bold=True)
    add_code_block(slide, ["./minvault install"], 7.38, 2.93, 5.15, 0.66, 13)
    add_number(slide, 3, 4.55, 3.97, "mint")
    add_text(slide, "Ouvrir le portail", 5.12, 4.01, 2.05, 0.28,
             size=14, color="white", bold=True)
    add_code_block(slide, ["https://portal.localhost:8443/ui"],
                   7.38, 3.87, 5.15, 0.66, 13)
    add_box(slide, 4.55, 4.88, 7.98, 1.15, "panel2", "gold")
    add_text(slide, "À protéger", 4.81, 5.1, 1.45, 0.25,
             size=13, color="gold", bold=True)
    add_text(slide, "Les secrets générés restent dans .env (ignoré par Git). Gardez ce fichier et la clé SSE dans un emplacement protégé; ne les copiez jamais dans une capture.",
             6.25, 5.04, 5.96, 0.73, size=12, color="white")

    # 8. Portal screenshot: list and upload
    slide = new_slide(
        prs, "Tutoriel 2/4 · déposer et retrouver un fichier",
        "Le portail limite l’écran aux buckets autorisés au compte connecté.",
        "Capture issue de docs/video/minvault-tutoriel.mp4 · données de démonstration",
    )
    add_image(slide, "portal-files.png", 0.7, 1.87, 7.25, 4.08)
    add_label(slide, "Dans le portail", 8.35, 1.99, 3.7, "gold")
    add_bullets(slide, [
        "Choisir le bucket documents ou media.",
        "Sélectionner un fichier; la clé est optionnelle.",
        "Envoyer, filtrer la liste, puis télécharger.",
        "Ouvrir « Versions » pour consulter l’historique.",
    ], 8.28, 2.38, 4.22, 2.6, size=14, color="white", gap=13)
    add_box(slide, 8.35, 5.22, 4.12, 0.74, "panel2", "mint")
    add_text(slide, "Astuce", 8.58, 5.42, 0.83, 0.22,
             size=12, color="mint", bold=True)
    add_text(slide, "Utiliser une clé lisible, ex. rapports/2026/bilan.pdf.",
             9.45, 5.37, 2.73, 0.35, size=11, color="white")

    # 9. Versions
    slide = new_slide(
        prs, "Tutoriel 3/4 · restaurer une version",
        "Une restauration non destructive remet une ancienne version au premier plan sans effacer l’historique.",
        "Capture issue de docs/video/minvault-tutoriel.mp4 · portail MinVault",
    )
    add_image(slide, "portal-versions.png", 0.7, 1.87, 7.25, 4.08)
    add_label(slide, "Scénario à reproduire", 8.35, 1.99, 3.7, "mint")
    restore_steps = [
        "Envoyer rapport.txt (version 1).",
        "Modifier le fichier et le renvoyer sous la même clé.",
        "Ouvrir « Versions », puis choisir une version archivée.",
        "Cliquer « Restaurer » : une nouvelle version courante est créée.",
    ]
    add_bullets(slide, restore_steps, 8.28, 2.38, 4.22, 2.95,
                size=13, color="white", gap=11)
    add_box(slide, 8.35, 5.58, 4.12, 0.55, "panel2", "gold")
    add_text(slide, "Historique conservé après restauration.",
             8.55, 5.75, 3.72, 0.2, size=11, color="gold", bold=True)

    # 10. Backup proof
    slide = new_slide(
        prs, "Tutoriel 4/4 · sauvegarder et prouver le retour",
        "Une sauvegarde est crédible quand une restauration de test retrouve les mêmes checksums.",
        "Capture issue de docs/video/minvault-tutoriel.mp4 · une exécution de démonstration",
    )
    add_image(slide, "restore-test-pass.png", 0.7, 1.87, 7.25, 4.08)
    add_label(slide, "Le flux", 8.35, 1.99, 3.7, "gold")
    add_bullets(slide, [
        "rclone copie les buckets vers une zone de staging.",
        "restic crée un snapshot chiffré et dédupliqué.",
        "Le test supprime les données témoins, restaure, puis compare SHA-256.",
    ], 8.28, 2.34, 4.22, 2.25, size=13, color="white", gap=11)
    add_code_block(slide, [
        "docker compose run --rm backup \\",
        "  /usr/local/bin/restore-test.sh",
    ], 8.35, 4.88, 4.12, 0.78, 10)
    add_text(slide, "Dans cette vidéo : PASS · RTO 24 s · RPO 21 s. Résultat d’un essai enregistré, pas une garantie générale.",
             8.38, 5.86, 4.02, 0.52, size=10, color="mint", bold=True)

    # 11. Monitoring
    slide = new_slide(
        prs, "Observer l’état du service",
        "Grafana rassemble l’état du cluster, les sauvegardes, la capacité et les alertes.",
        "Capture issue de docs/video/minvault-tutoriel.mp4 · valeurs à l’instant de l’enregistrement",
    )
    add_image(slide, "grafana.png", 0.7, 1.87, 7.25, 4.08)
    add_label(slide, "Que regarder ?", 8.35, 1.99, 3.7, "blue")
    add_bullets(slide, [
        "Nœuds MinIO disponibles.",
        "Dernière sauvegarde réussie.",
        "Capacité libre et requêtes S3.",
        "Alertes actives : nœud absent, capacité basse, sauvegarde en échec ou trop ancienne.",
    ], 8.28, 2.34, 4.22, 2.95, size=13, color="white", gap=10)
    add_text(slide, "Le screenshot indique 4 nœuds et un succès de sauvegarde à cet instant; vérifier le dashboard actuel avant toute conclusion opérationnelle.",
             8.36, 5.47, 4.05, 0.67, size=10, color="muted")

    # 12. Security
    slide = new_slide(
        prs, "Sécurité : plusieurs couches complémentaires",
        "Aucune brique seule ne remplace la gestion des secrets et l’exploitation prudente.",
        "Sources : README.md · §14 · docs/runbook.md · §Chiffrement, audit et Object Lock",
    )
    add_card(slide, 0.7, 1.97, 5.78, 1.7, "TRANSPORT · NGINX / TLS",
             "Les clients passent par le reverse proxy. Le certificat auto-signé est réservé au développement.",
             "blue", 14, 12)
    add_card(slide, 6.82, 1.97, 5.78, 1.7, "IDENTITÉS · MOINDRE PRIVILÈGE",
             "Comptes dédiés, politiques par bucket et aucun accès anonyme; le compte root reste administratif.",
             "gold", 14, 12)
    add_card(slide, 0.7, 4.02, 5.78, 1.7, "DONNÉES · SSE-S3 / VERSIONNAGE",
             "Chiffrement au repos par défaut pour les nouveaux objets; les versions limitent l’impact d’une erreur.",
             "mint", 14, 12)
    add_card(slide, 6.82, 4.02, 5.78, 1.7, "RÉSILIENCE · OBJECT LOCK / AUDIT",
             "`backups-immutable` protège des suppressions avant rétention; les événements d’audit sont reçus en interne.",
             "blue", 14, 12)
    add_text(slide, "Le récepteur d’audit est best-effort et son journal local n’est pas inviolable face à un opérateur root.",
             0.82, 6.05, 11.6, 0.32, size=11, color="muted")

    # 13. Limits and production
    slide = new_slide(
        prs, "Limites à connaître avant la production",
        "Un déploiement fonctionnel en laboratoire n’est pas automatiquement un service haute disponibilité.",
        "Sources : README.md · §17 · docs/runbook.md · §3-2-1 · docs/adr/0001",
    )
    add_box(slide, 0.7, 1.98, 5.76, 3.95, "panel", "red")
    add_label(slide, "À ne pas surestimer", 0.98, 2.2, 4.8, "red")
    add_bullets(slide, [
        "Les 4 conteneurs partagent un hôte : une panne de machine touche toute la pile.",
        "minio-backup local n’est pas une copie hors site.",
        "Les certificats auto-signés ne conviennent pas aux utilisateurs de production.",
        "SSE-S3 est forward-only : les anciens objets ne sont pas chiffrés rétroactivement.",
    ], 0.95, 2.66, 5.05, 2.85, size=12, color="white", gap=11)
    add_box(slide, 6.85, 1.98, 5.76, 3.95, "panel", "mint")
    add_label(slide, "Pour aller plus loin", 7.14, 2.2, 4.8, "mint")
    add_bullets(slide, [
        "Configurer un Site B réellement indépendant et vérifier le miroir.",
        "Remplacer le certificat de développement par une chaîne TLS de confiance.",
        "Sauvegarder la clé maître SSE et RESTIC_PASSWORD hors de la machine.",
        "Documenter les objectifs RPO/RTO et tester régulièrement la restauration.",
    ], 7.1, 2.66, 5.05, 2.85, size=12, color="white", gap=11)
    add_box(slide, 0.78, 6.15, 11.7, 0.52, "panel2", "gold")
    add_text(slide, "La clé maître SSE n’est pas rotative : sa perte rend les objets chiffrés indéchiffrables.",
             1.02, 6.3, 11.18, 0.2, size=11, color="gold", bold=True,
             align=PP_ALIGN.CENTER)

    # 14. Live demo checklist
    slide = new_slide(
        prs, "Pour présenter MinVault en 5 minutes",
        "Une démonstration courte qui montre l’usage et les preuves, pas seulement les conteneurs.",
        "Sources : README.md · démarrage rapide · docs/runbook.md · scénario de restauration",
    )
    demo = [
        ("1", "INSTALLER", "`./minvault install`", "gold"),
        ("2", "DÉPOSER", "Envoyer un fichier dans documents.", "blue"),
        ("3", "RESTAURER", "Modifier, ouvrir Versions, restaurer.", "mint"),
        ("4", "VÉRIFIER", "Lancer le test; lire RESULT: PASS.", "gold"),
        ("5", "OBSERVER", "Consulter Grafana et l’état des nœuds.", "blue"),
    ]
    for index, (number, title, body, accent) in enumerate(demo):
        x = 0.68 + index * 2.54
        add_box(slide, x, 2.15, 2.18, 2.3, "panel", accent)
        add_number(slide, number, x + 0.2, 2.38, accent)
        add_text(slide, title, x + 0.2, 3.05, 1.82, 0.3,
                 size=13, color=accent, bold=True)
        add_text(slide, body, x + 0.2, 3.52, 1.82, 0.7,
                 size=11, color="white")
    add_box(slide, 0.7, 5.0, 11.95, 0.98, "panel2", "line")
    add_text(slide, "Idée centrale", 0.95, 5.22, 1.65, 0.22,
             size=12, color="gold", bold=True)
    add_text(slide, "Une sauvegarde n’est prouvée que lorsqu’une restauration réussit et que l’intégrité est vérifiée.",
             2.6, 5.17, 9.7, 0.38, size=15, color="white")

    # 15. References
    slide = new_slide(
        prs, "Pour refaire le parcours et approfondir",
        "Tous les éléments présentés sont documentés dans le dépôt MinVault.",
        "Images du portail, Grafana et test : docs/video/minvault-tutoriel.mp4",
    )
    references = [
        ("README.md", "Vue d’ensemble, architecture, installation et fonctionnalités."),
        ("docs/runbook.md", "Commandes d’exploitation, sauvegarde, Object Lock et miroir Site B."),
        ("GLOSSARY.md", "Définitions du vocabulaire MinVault."),
        ("docs/adr/0001-sse-s3-static-key-forward-only.md", "Décision et risques de la clé maître SSE."),
        ("api/portal/templates/", "Sources des vues fichiers et historique des versions."),
        ("docs/presentation/assets/", "Captures intégrées au présent support."),
    ]
    for index, (path, description) in enumerate(references):
        y = 1.9 + index * 0.68
        add_box(slide, 0.72, y, 11.9, 0.55, "panel", "line")
        add_text(slide, path, 0.93, y + 0.16, 4.2, 0.2,
                 size=11, color="gold", bold=True, font=MONO)
        add_text(slide, description, 5.1, y + 0.15, 7.25, 0.22,
                 size=11, color="white")
    add_text(slide, "MinVault · stockage objet S3 auto-hébergé · projet L2 Cloud",
             0.83, 6.28, 11.6, 0.3, size=15, color="mint", bold=True,
             align=PP_ALIGN.CENTER)

    prs.save(OUTPUT)
    print(f"Présentation créée : {OUTPUT.relative_to(ROOT)} ({len(prs.slides)} diapositives)")


if __name__ == "__main__":
    build()