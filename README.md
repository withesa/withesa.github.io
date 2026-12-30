# WithEsa

Kumpulan catatan HTML satu file, diterbitkan lewat GitHub Pages: https://withesa.repodevs.com

## Menambah catatan

1. Simpan file di `notes/<kategori>/<nama-file>.html`. Subfolder boleh, misalnya `notes/python/django/`.
2. Isi `<title>` dan `<meta name="description">`. Build memberi peringatan kalau tidak ada.
3. Commit dan push ke `main`. Index, `feed.xml`, dan `sitemap.xml` diperbarui otomatis.

Index memakai `<title>`, `<meta name="description">`, nama folder (kategori), tanggal commit pertama, dan tanggal commit terakhir.
Mengganti nama file akan mengubah URL-nya.

Favicon dan tag Open Graph (preview link) ditambahkan otomatis saat build, memakai avatar organisasi di `static/favicon.png`.

## Draft dan catatan tersembunyi

- File atau folder berawalan `_` atau `.` (misalnya `_draft.html`) tidak diterbitkan.
- Catatan dengan `<meta name="robots" content="noindex">` tetap bisa dibuka lewat link, tapi tidak muncul di index, feed, dan sitemap.

## Pratinjau lokal

    make start

Buka http://localhost:8000. Pengaturan situs (`SITE_TITLE`, `SITE_DESC`, `SITE_URL`) ada di awal `scripts/build.py`.
