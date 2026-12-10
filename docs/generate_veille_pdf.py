"""Build the two-page, dependency-free PDF companion to veille-technologique.md."""
from pathlib import Path


PAGES = [
    [
        ("MinVault | VEILLE TECHNOLOGIQUE", 19),
        ("Stockage objet S3 auto-heberge | Decembre 2026", 11),
        ("", 10),
        ("COMPARATIF DES SERVEURS OBJET", 14),
        ("MinIO", 12),
        ("API S3 populaire et deployment distribue par erasure coding. Approprie a", 10),
        ("une plateforme objet dediee et une demonstration pedagogique compacte.", 10),
        ("Limites : exploitation distribuée exigeante ; editions, fonctions et licence", 10),
        ("a revalider selon la version. MinVault le retient pour son axe S3 direct.", 10),
        ("", 8),
        ("Ceph Object Gateway (RGW)", 12),
        ("Expose des interfaces S3 et Swift sur Ceph, avec gestion utilisateur et", 10),
        ("options multisite. Convient aux organisations qui exploitent deja Ceph ou", 10),
        ("qui veulent unir objet, bloc et fichier. Limites : empreinte et complexite", 10),
        ("d'exploitation superieures ; cluster, maintenance et diagnostic requis.", 10),
        ("", 8),
        ("SeaweedFS", 12),
        ("Architecture distribuee avec masters, volumes et filer, plus API S3.", 10),
        ("Peut convenir a une plateforme distribuee legere. Limites : composants", 10),
        ("a exploiter et compatibilite S3 a valider operation par operation.", 10),
        ("", 8),
        ("Garage", 12),
        ("Stockage objet auto-heberge concu pour des clusters compacts et multisite.", 10),
        ("S3 est son interface d'acces. Limites : verifier ecosysteme, operations", 10),
        ("S3 requises, outillage et capacite de support pour la version ciblee.", 10),
        ("", 8),
        ("RESUME", 12),
        ("MinIO convient au perimetre de MinVault. RGW est interessant si Ceph est", 10),
        ("deja exploite ; SeaweedFS et Garage meritent un prototype selon les besoins.", 10),
        ("Cette synthese qualitative n'est pas un benchmark. Le cluster MinVault", 10),
        ("mono-hote ne protege pas d'une perte du site entier.", 10),
    ],
    [
        ("MinVault | SAUVEGARDE, CHOIX ET SOURCES", 16),
        ("RESTIC ET RCLONE : COMPLEMENTAIRES, PAS DES SERVEURS OBJET", 12),
        ("rclone synchronise et transfere vers divers stockages S3. Examiner les", 10),
        ("effets de sync, suppressions, metadonnees et versions avant automatisation.", 10),
        ("restic cree des snapshots chiffres et dedupliques sur un backend. Garder", 10),
        ("les secrets hors du depot sauvegarde, definir la retention, surveiller les", 10),
        ("jobs et tester regulierement une restauration complete.", 10),
        ("", 8),
        ("RECOMMANDATION POUR MINVAULT", 12),
        ("Conserver MinIO pour demontrer API S3, politiques, console, monitoring et", 10),
        ("sauvegardes dans le contexte du projet. Ce choix n'est pas universel :", 10),
        ("Ceph RGW s'integre a Ceph ; SeaweedFS ou Garage peuvent mieux cadrer", 10),
        ("certains clusters compacts ou multisites. Comparer les operations, la", 10),
        ("reprise, les licences et l'exploitation sur les versions visees.", 10),
        ("", 8),
        ("SOURCES PRIMAIRES", 12),
        ("MinIO distributed / erasure coding:", 10),
        ("github.com/minio/minio/blob/master/docs/distributed/README.md", 9),
        ("MinIO projet et licence: github.com/minio/minio", 10),
        ("Ceph RGW: docs.ceph.com/en/latest/radosgw/", 10),
        ("Ceph multisite: docs.ceph.com/en/latest/radosgw/multisite/", 10),
        ("SeaweedFS: github.com/seaweedfs/seaweedfs", 10),
        ("Garage: garagehq.deuxfleurs.fr/documentation/", 10),
        ("restic: restic.readthedocs.io/en/stable/", 10),
        ("rclone S3: rclone.org/s3/", 10),
        ("", 8),
        ("Sources consultees en decembre 2026. Fonctions, licences et exigences", 9),
        ("evoluent : confirmer dans la documentation amont avant une decision.", 9),
    ],
]


def pdf_escape(value: str) -> bytes:
    data = value.encode("cp1252", "replace")
    return b"(" + data.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def main() -> None:
    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R 5 0 R] /Count 2 >>")
    for page in PAGES:
        page_number = 3 + len(objects) - 2
        content_number = page_number + 1
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 7 0 R >> >> /Contents {content_number} 0 R >>".encode()
        )
        commands = [b"BT", b"/F1 10 Tf", b"48 796 Td"]
        for index, (line, size) in enumerate(page):
            if index:
                commands.append(b"0 -23 Td")
            commands.append(f"/F1 {size} Tf".encode())
            commands.append(pdf_escape(line))
            commands.append(b"Tj")
        commands.append(b"ET")
        stream = b" ".join(commands)
        objects.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    Path(__file__).with_name("veille-technologique.pdf").write_bytes(output)


if __name__ == "__main__":
    main()
