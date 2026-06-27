import os
import re
import sqlite3
from datetime import datetime
from flask import Flask, render_template, request, redirect, send_from_directory

app = Flask(__name__)

HARGA = {
    "Mineral": {
        "19 Liter": 5000,
        "5 Liter": 3000,
        "10 Liter": 4000,
        "15 Liter": 4000,
        "Drigen 19 Liter": 5000
    },

    "Hexagonal": {
        "19 Liter": 10000,
        "5 Liter": 4000,
        "10 Liter": 6000,
        "15 Liter": 8000,
        "Drigen 19 Liter": 10000
    },

    "Alkaline": {
        "19 Liter": 20000,
        "5 Liter": 8000,
        "10 Liter": 12000,
        "15 Liter": 17000,
        "Drigen 19 Liter": 20000
    }
}

# ==========================
# DATABASE
# ==========================

def init_db():
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS pesanan(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nomor_kupon INTEGER UNIQUE,
        jenis_air TEXT,
        ukuran TEXT,
        jumlah INTEGER,
        tutup INTEGER,
        segel INTEGER,
        tisu INTEGER,
        harga INTEGER,
        total INTEGER,
        nama_pelanggan TEXT,
        metode TEXT,
        sales TEXT,
        nomor_kupon_akhir INTEGER
    )       
    """)

    cursor.execute("PRAGMA table_info(pesanan)")
    kolom_pesanan = [kolom[1] for kolom in cursor.fetchall()]

    if "metode" not in kolom_pesanan:
        cursor.execute("ALTER TABLE pesanan ADD COLUMN metode TEXT")

    if "sales" not in kolom_pesanan:
        cursor.execute("ALTER TABLE pesanan ADD COLUMN sales TEXT")

    if "nomor_kupon_akhir" not in kolom_pesanan:
        cursor.execute("ALTER TABLE pesanan ADD COLUMN nomor_kupon_akhir INTEGER")
        cursor.execute("""
        UPDATE pesanan
        SET nomor_kupon_akhir = nomor_kupon
        WHERE nomor_kupon_akhir IS NULL
        """)

    if "pengantar" in kolom_pesanan:
        cursor.execute("""
        UPDATE pesanan
        SET sales = pengantar
        WHERE sales IS NULL
        """)

    cursor.execute("""
    SELECT id, jenis_air, ukuran, harga, nama_pelanggan
    FROM pesanan
    WHERE metode IS NULL
    """)

    pesanan_lama = cursor.fetchall()

    for id_pesanan, jenis_air, ukuran, harga, nama_pelanggan in pesanan_lama:
        harga_toko = HARGA.get(jenis_air, {}).get(ukuran)
        metode = "Toko"

        if harga_toko is not None and harga == harga_toko + 1000:
            metode = "Antar"

        if nama_pelanggan not in (None, "", "-"):
            metode = "Antar"

        cursor.execute(
            "UPDATE pesanan SET metode=? WHERE id=?",
            (metode, id_pesanan)
        )

    cursor.execute("""
    UPDATE pesanan
    SET sales = '-'
    WHERE sales IS NULL
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS pengaturan(
        id INTEGER PRIMARY KEY,
        kupon_awal INTEGER
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sales_harian(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nama TEXT
    )
    """)

    cursor.execute("""
    SELECT name
    FROM sqlite_master
    WHERE type='table' AND name='pengantar_harian'
    """)

    if cursor.fetchone() is not None:
        cursor.execute("""
        INSERT INTO sales_harian(nama)
        SELECT nama
        FROM pengantar_harian
        WHERE nama NOT IN (SELECT nama FROM sales_harian)
        """)

    conn.commit()
    conn.close()


init_db()


def buat_nama_file(teks):

    teks = teks.strip().lower()
    teks = re.sub(r"[^a-z0-9]+", "-", teks)
    teks = teks.strip("-")

    if teks == "":
        teks = "laporan"

    return teks


def ambil_data_laporan(cursor):

    cursor.execute("""
    SELECT
        id,
        nomor_kupon,
        nomor_kupon_akhir,
        jenis_air,
        ukuran,
        jumlah,
        tutup,
        segel,
        tisu,
        harga,
        total,
        nama_pelanggan,
        metode,
        sales
    FROM pesanan
    WHERE metode = 'Toko'
    ORDER BY id DESC
    """)

    data_toko = cursor.fetchall()

    cursor.execute("""
    SELECT
        id,
        nomor_kupon,
        nomor_kupon_akhir,
        jenis_air,
        ukuran,
        jumlah,
        tutup,
        segel,
        tisu,
        harga,
        total,
        nama_pelanggan,
        metode,
        sales
    FROM pesanan
    WHERE metode IN ('Antar', 'Sales')
    ORDER BY id DESC
    """)

    data_antar = cursor.fetchall()

    cursor.execute("""
    SELECT nama
    FROM sales_harian
    ORDER BY id
    """)

    sales = cursor.fetchall()

    cursor.execute("""
    SELECT IFNULL(SUM(total),0)
    FROM pesanan
    """)

    total_semua = cursor.fetchone()[0]

    cursor.execute("""
    SELECT IFNULL(SUM(total),0)
    FROM pesanan
    WHERE metode = 'Toko'
    """)

    total_toko = cursor.fetchone()[0]

    cursor.execute("""
    SELECT IFNULL(SUM(total),0)
    FROM pesanan
    WHERE metode IN ('Antar', 'Sales')
    """)

    total_antar = cursor.fetchone()[0]

    cursor.execute("""
    SELECT jenis_air, ukuran, SUM(jumlah), SUM(total)
    FROM pesanan
    WHERE metode = 'Toko'
    GROUP BY jenis_air, ukuran
    ORDER BY jenis_air, ukuran
    """)

    rekap_toko = cursor.fetchall()

    rekap_toko_group = []

    for jenis_air, ukuran, jumlah, total in rekap_toko:
        if not rekap_toko_group or rekap_toko_group[-1]["jenis_air"] != jenis_air:
            rekap_toko_group.append({
                "jenis_air": jenis_air,
                "jumlah": 0,
                "total": 0,
                "items": []
            })

        rekap_toko_group[-1]["jumlah"] += jumlah
        rekap_toko_group[-1]["total"] += total
        rekap_toko_group[-1]["items"].append({
            "ukuran": ukuran,
            "jumlah": jumlah,
            "total": total
        })

    cursor.execute("""
    SELECT sales, jenis_air, ukuran, SUM(jumlah), SUM(total)
    FROM pesanan
    WHERE metode IN ('Antar', 'Sales')
    GROUP BY sales, jenis_air, ukuran
    ORDER BY sales, jenis_air, ukuran
    """)

    rekap_antar = cursor.fetchall()

    rekap_antar_group = []

    for sales_nama, jenis_air, ukuran, jumlah, total in rekap_antar:
        if not rekap_antar_group or rekap_antar_group[-1]["nama"] != sales_nama:
            rekap_antar_group.append({
                "nama": sales_nama,
                "total": 0,
                "items": []
            })

        grup_sales = rekap_antar_group[-1]
        grup_sales["total"] += total

        if not grup_sales["items"] or grup_sales["items"][-1]["jenis_air"] != jenis_air:
            grup_sales["items"].append({
                "jenis_air": jenis_air,
                "jumlah": 0,
                "total": 0,
                "ukuran": []
            })

        grup_air = grup_sales["items"][-1]
        grup_air["jumlah"] += jumlah
        grup_air["total"] += total
        grup_air["ukuran"].append({
            "nama": ukuran,
            "jumlah": jumlah,
            "total": total
        })

    return {
        "data_toko": data_toko,
        "data_antar": data_antar,
        "data_Sales": data_antar,
        "sales": sales,
        "Sales": sales,
        "total_semua": total_semua,
        "total_toko": total_toko,
        "total_antar": total_antar,
        "total_Sales": total_antar,
        "rekap_toko": rekap_toko,
        "rekap_toko_group": rekap_toko_group,
        "rekap_antar_group": rekap_antar_group,
        "rekap_Sales_group": rekap_antar_group
    }


# ==========================
# HOME
# ==========================

@app.route("/")
def index():

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("SELECT kupon_awal FROM pengaturan WHERE id=1")
    data = cursor.fetchone()

    if data is None:
        conn.close()
        return redirect("/setup")

    cursor.execute("""
    SELECT nama
    FROM sales_harian
    ORDER BY id
    """)

    sales = cursor.fetchall()

    conn.close()

    return render_template("index.html", sales=sales)

@app.route("/setup")
def setup():

    return render_template("setup.html")

@app.route("/simpan_setup", methods=["POST"])
def simpan_setup():

    nomor = int(request.form["nomor"])

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("""
    INSERT OR REPLACE INTO pengaturan(
        id,
        kupon_awal
    )

    VALUES(1,?)
    """,(nomor,))

    conn.commit()
    conn.close()

    return redirect("/data")

@app.route("/simpan_sales", methods=["POST"])
@app.route("/simpan_Sales", methods=["POST"])
def simpan_sales():

    nama_sales = request.form.getlist("nama_sales")
    nama_sales += request.form.getlist("nama_Sales")
    nama_sales = [nama.strip() for nama in nama_sales if nama.strip()]

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("DELETE FROM sales_harian")

    for nama in nama_sales:
        cursor.execute(
            "INSERT INTO sales_harian(nama) VALUES(?)",
            (nama,)
        )

    conn.commit()
    conn.close()

    return redirect("/data")

@app.route("/reset_sales")
@app.route("/reset_Sales")
def reset_sales():

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("DELETE FROM sales_harian")

    conn.commit()
    conn.close()

    return redirect("/data")

# ==========================
# SIMPAN
# ==========================

@app.route("/simpan", methods=["POST"])
def simpan():

    jenis_air = request.form["jenis_air"]
    ukuran = request.form["ukuran"]
    jumlah = int(request.form["jumlah"])
    metode = request.form["metode"]
    nama = request.form["nama"]
    sales = request.form.get("sales", "-")
    harga = HARGA[jenis_air][ukuran]

    if metode == "Toko":
        nama = "Toko"
        sales = "-"

    if metode == "Sales":
        harga += 1000

        if sales == "":
            sales = "-"

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    ukuran_berkupon = ukuran == "19 Liter"

    if ukuran_berkupon:

        cursor.execute("""
        SELECT MAX(COALESCE(nomor_kupon_akhir, nomor_kupon))
        FROM pesanan
        """)

        hasil = cursor.fetchone()[0]

        cursor.execute("""
        SELECT kupon_awal
        FROM pengaturan
        WHERE id=1
        """)

        awal = cursor.fetchone()[0]

        if hasil is None:
            nomor_awal = awal
        else:
            nomor_awal = hasil + 1

        nomor_akhir = nomor_awal + jumlah - 1
        total = harga * jumlah

        cursor.execute("""
            INSERT INTO pesanan(
                nomor_kupon,
                nomor_kupon_akhir,
                jenis_air,
                ukuran,
                jumlah,
                tutup,
                segel,
                tisu,
                harga,
                total,
                nama_pelanggan,
                metode,
                sales
                )

            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            nomor_awal,
            nomor_akhir,
            jenis_air,
            ukuran,
            jumlah,
            jumlah,
            jumlah,
            jumlah,
            harga,
            total,
            nama,
            metode,
            sales
        ))

    else:

        total = harga * jumlah

        cursor.execute("""
            INSERT INTO pesanan(
                nomor_kupon,
                nomor_kupon_akhir,
                jenis_air,
                ukuran,
                jumlah,
                tutup,
                segel,
                tisu,
                harga,
                total,
                nama_pelanggan,
                metode,
                sales
                )

            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            None,
            None,
            jenis_air,
            ukuran,
            jumlah,
            "-",
            "-",
            "-",
            harga,
            total,
            nama,
            metode,
            sales
        ))

    conn.commit()
    conn.close()

    return redirect("/data")


# ==========================
# LIHAT DATA
# ==========================

@app.route("/data")
def data():

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    laporan = ambil_data_laporan(cursor)

    conn.close()

    return render_template(
    "data.html",
    **laporan
)


@app.route("/simpan_laporan", methods=["POST"])
def simpan_laporan():

    nama_laporan = request.form["nama_laporan"].strip()
    waktu = datetime.now()
    nama_file = buat_nama_file(nama_laporan)

    if nama_file == "laporan":
        nama_laporan = "Laporan Penjualan"

    nama_file = f"{waktu.strftime('%Y-%m-%d_%H-%M-%S')}_{nama_file}.html"

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    laporan = ambil_data_laporan(cursor)

    html = render_template(
        "laporan.html",
        nama_laporan=nama_laporan,
        tanggal=waktu.strftime("%d-%m-%Y %H:%M"),
        **laporan
    )

    folder_arsip = os.path.join(app.root_path, "arsip_laporan")
    os.makedirs(folder_arsip, exist_ok=True)

    path_laporan = os.path.join(folder_arsip, nama_file)

    with open(path_laporan, "w", encoding="utf-8") as file:
        file.write(html)

    cursor.execute("DELETE FROM pesanan")
    cursor.execute("DELETE FROM sales_harian")
    cursor.execute("DELETE FROM pengaturan")

    conn.commit()
    conn.close()

    return redirect("/arsip")


@app.route("/arsip")
def arsip():

    folder_arsip = os.path.join(app.root_path, "arsip_laporan")
    os.makedirs(folder_arsip, exist_ok=True)

    files = []

    for nama_file in os.listdir(folder_arsip):
        if nama_file.endswith(".html"):
            path_file = os.path.join(folder_arsip, nama_file)
            files.append({
                "nama": nama_file,
                "waktu": datetime.fromtimestamp(os.path.getmtime(path_file))
            })

    files.sort(key=lambda file: file["waktu"], reverse=True)

    return render_template("arsip.html", files=files)


@app.route("/arsip_laporan/<path:nama_file>")
def buka_arsip(nama_file):

    folder_arsip = os.path.join(app.root_path, "arsip_laporan")

    return send_from_directory(folder_arsip, nama_file)


# ==========================
# HAPUS
# ==========================

@app.route("/hapus/<int:id>")
def hapus(id):

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("DELETE FROM pesanan WHERE id=?", (id,))

    conn.commit()
    conn.close()

    return redirect("/data")

@app.route("/reset_kupon")
def reset_kupon():

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("DELETE FROM pengaturan")

    conn.commit()
    conn.close()

    return redirect("/setup")


if __name__ == "__main__":
    app.run(host="0.0.0.0")