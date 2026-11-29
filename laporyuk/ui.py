"""Modul ui: tampilan GUI LaporYuk memakai Tkinter, dibagi dua tab.

Class di modul ini:
- TabelLaporan: tabel + pencarian + pengurutan (dipakai ulang di kedua tab).
- TabLapor: tab untuk user (form lapor + daftar laporan, hanya lihat).
- TabPetugas: tab untuk petugas (dikunci PIN; ubah status, hapus, grafik).
- AplikasiLaporYuk: jendela utama yang menyatukan kedua tab.

Semua logika data ada di services.py; modul ini hanya mengatur tampilan.
"""

import tkinter as tk
from datetime import date
from tkinter import messagebox, ttk

from laporyuk.models import STATUS_VALID
from laporyuk.services import (
    KOLOM_CARI, KUNCI_URUT, cari_linear, filter_laporan, urutkan_merge,
)

# PIN sederhana untuk masuk ke tab petugas (bukan keamanan sungguhan)
PIN_PETUGAS = "666666"

# Pilihan jenis kerusakan yang umum (pengguna tetap boleh mengetik sendiri)
JENIS_UMUM = (
    "Jalan Berlubang", "Lampu Mati", "Tempat Sampah Rusak", "Keran Bocor",
    "AC Rusak", "Kursi Rusak", "Pintu Rusak", "Atap Bocor", "Wi-Fi Mati",
)

# Judul dan lebar tiap kolom tabel
JUDUL_KOLOM = {
    "id": "ID", "jenis": "Jenis", "lokasi": "Lokasi",
    "deskripsi": "Deskripsi", "tanggal": "Tanggal", "status": "Status",
}
LEBAR_KOLOM = {
    "id": 70, "jenis": 150, "lokasi": 170,
    "deskripsi": 320, "tanggal": 90, "status": 90,
}

# Warna latar baris tabel dan warna batang grafik per status
WARNA_BARIS = {"Menunggu": "#FFF3CD", "Diproses": "#CCE5FF", "Selesai": "#D4EDDA"}
WARNA_BATANG = {"Menunggu": "#F0AD4E", "Diproses": "#337AB7", "Selesai": "#5CB85C"}


class TabelLaporan(ttk.Frame):
    """Komponen tabel laporan lengkap dengan pencarian dan pengurutan.

    Dipakai di tab user (tanpa filter status) dan tab petugas
    (dengan filter status).

    Attributes:
        service (LaporanService): Sumber data.
        kolom_urut (str): Kolom yang sedang dipakai untuk mengurutkan.
        menurun (bool): True jika urutan sedang besar ke kecil.
    """

    def __init__(self, induk, service, dengan_filter=False):
        """Membangun kotak cari, tabel, dan info jumlah data.

        Args:
            induk: Widget induk (tab).
            service (LaporanService): Service yang sudah memuat data.
            dengan_filter (bool): True untuk menampilkan filter status.
        """
        super().__init__(induk)
        self.service = service
        self.kolom_urut = "id"
        self.menurun = False

        # Variabel yang terhubung ke widget input
        self.var_cari = tk.StringVar()
        self.var_kolom_cari = tk.StringVar(value="Semua")
        self.var_filter = tk.StringVar(value="Semua")

        # Urutan pack penting: info (bawah) dibuat sebelum tabel
        self._buat_pencarian(dengan_filter)
        self.label_info = ttk.Label(self, anchor="w", padding=(0, 3))
        self.label_info.pack(side="bottom", fill="x")
        self._buat_tabel()

        # Pencarian "langsung": tabel disegarkan setiap kali teks berubah
        self.var_cari.trace_add("write", lambda *_: self.segarkan())
        self.segarkan()

    def _buat_pencarian(self, dengan_filter):
        """Membuat baris atas: kotak cari, pilihan kolom, (opsional) filter."""
        bingkai = ttk.Frame(self, padding=(0, 0, 0, 5))
        bingkai.pack(side="top", fill="x")

        ttk.Label(bingkai, text="Cari:").pack(side="left")
        ttk.Entry(bingkai, textvariable=self.var_cari, width=28).pack(side="left", padx=5)

        ttk.Label(bingkai, text="di kolom:").pack(side="left", padx=(10, 0))
        kolom = ttk.Combobox(bingkai, textvariable=self.var_kolom_cari,
                             values=("Semua",) + KOLOM_CARI, state="readonly", width=11)
        kolom.pack(side="left", padx=5)
        kolom.bind("<<ComboboxSelected>>", lambda e: self.segarkan())

        if dengan_filter:
            ttk.Label(bingkai, text="Status:").pack(side="left", padx=(15, 0))
            filter_status = ttk.Combobox(bingkai, textvariable=self.var_filter,
                                         values=("Semua",) + STATUS_VALID,
                                         state="readonly", width=11)
            filter_status.pack(side="left", padx=5)
            filter_status.bind("<<ComboboxSelected>>", lambda e: self.segarkan())

    def _buat_tabel(self):
        """Membuat Treeview dengan scrollbar dan warna per status."""
        bingkai = ttk.Frame(self)
        bingkai.pack(side="top", fill="both", expand=True)

        self.tree = ttk.Treeview(bingkai, columns=KOLOM_CARI, show="headings",
                                 selectmode="browse", height=10)
        for kolom in KOLOM_CARI:
            # **opsi: hanya kolom yang bisa diurutkan yang diberi perintah klik
            opsi = {}
            if kolom in KUNCI_URUT:
                opsi["command"] = lambda k=kolom: self.urut_kolom(k)
            self.tree.heading(kolom, text=JUDUL_KOLOM[kolom], **opsi)
            self.tree.column(kolom, width=LEBAR_KOLOM[kolom],
                             stretch=(kolom == "deskripsi"))

        for status, warna in WARNA_BARIS.items():
            self.tree.tag_configure(status, background=warna, foreground="black")

        gulir = ttk.Scrollbar(bingkai, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=gulir.set)
        self.tree.pack(side="left", fill="both", expand=True)
        gulir.pack(side="right", fill="y")

        self.tree.bind("<Double-1>", lambda e: self.lihat_detail())

    def ambil_tampilan(self):
        """Menghitung data yang tampil: filter status -> cari -> urutkan.

        Returns:
            list[Laporan]: Data yang akan ditampilkan di tabel.
        """
        data = self.service.daftar

        if self.var_filter.get() != "Semua":
            data = filter_laporan(data, status=self.var_filter.get())

        kolom = self.var_kolom_cari.get()
        if kolom == "Semua":
            data = cari_linear(data, self.var_cari.get())
        else:
            data = cari_linear(data, self.var_cari.get(), kolom)

        return urutkan_merge(data, self.kolom_urut, self.menurun)

    def segarkan(self):
        """Mengisi ulang tabel, judul kolom, dan info jumlah data."""
        tampil = self.ambil_tampilan()

        self.tree.delete(*self.tree.get_children())
        for lap in tampil:
            self.tree.insert(
                "", "end", iid=lap.id, tags=(lap.status,),
                values=(lap.id, lap.jenis, lap.lokasi,
                        lap.deskripsi, lap.tanggal, lap.status),
            )

        for kolom in KOLOM_CARI:
            judul = JUDUL_KOLOM[kolom]
            if kolom == self.kolom_urut:
                judul += " ▼" if self.menurun else " ▲"
            self.tree.heading(kolom, text=judul)

        self.label_info.config(
            text=f"Menampilkan {len(tampil)} dari {len(self.service.daftar)} laporan")

    def urut_kolom(self, kolom):
        """Dipanggil saat judul kolom diklik: ganti kolom atau balik arah."""
        if kolom == self.kolom_urut:
            self.menurun = not self.menurun
        else:
            self.kolom_urut, self.menurun = kolom, False
        self.segarkan()

    def id_terpilih(self):
        """Mengambil ID baris yang dipilih.

        Returns:
            str | None: ID laporan, atau None (disertai pesan) jika belum memilih.
        """
        pilihan = self.tree.selection()
        if not pilihan:
            messagebox.showinfo("Pilih laporan", "Klik salah satu baris laporan dulu.")
            return None
        return pilihan[0]

    def lihat_detail(self):
        """Menampilkan detail lengkap laporan yang di-double-click."""
        pilihan = self.tree.selection()
        if not pilihan:
            return
        lap = self.service.cari_id(pilihan[0])
        if lap is not None:
            messagebox.showinfo(
                f"Detail {lap.id}",
                f"Jenis     : {lap.jenis}\nLokasi    : {lap.lokasi}\n"
                f"Tanggal   : {lap.tanggal}\nStatus    : {lap.status}\n\n"
                f"Deskripsi :\n{lap.deskripsi}",
            )


class TabLapor(ttk.Frame):
    """Tab untuk user: mengirim laporan baru dan melihat daftar laporan.

    user tidak bisa mengubah status atau menghapus laporan.

    Attributes:
        service (LaporanService): Penyimpan dan pengelola data.
        setelah_simpan (callable): Dipanggil setelah laporan berhasil disimpan.
        tabel (TabelLaporan): Tabel daftar laporan (hanya lihat).
    """

    def __init__(self, induk, service, setelah_simpan):
        """Membangun form laporan dan tabel daftar laporan.

        Args:
            induk: Widget induk (Notebook).
            service (LaporanService): Service tempat laporan disimpan.
            setelah_simpan (callable): Callback setelah simpan berhasil.
        """
        super().__init__(induk, padding=10)
        self.service = service
        self.setelah_simpan = setelah_simpan

        form = ttk.LabelFrame(self, text="Buat Laporan Baru", padding=10)
        form.pack(side="top", fill="x")
        form.columnconfigure(1, weight=1)

        ttk.Label(form, text="Jenis kerusakan").grid(row=0, column=0, sticky="w", pady=3)
        self.var_jenis = tk.StringVar()
        ttk.Combobox(form, textvariable=self.var_jenis,
                     values=JENIS_UMUM).grid(row=0, column=1, sticky="ew", pady=3)

        ttk.Label(form, text="Lokasi").grid(row=1, column=0, sticky="w", pady=3)
        self.var_lokasi = tk.StringVar()
        ttk.Entry(form, textvariable=self.var_lokasi).grid(
            row=1, column=1, sticky="ew", pady=3)

        ttk.Label(form, text="Deskripsi").grid(row=2, column=0, sticky="nw", pady=3)
        self.teks_deskripsi = tk.Text(form, height=4, width=60)
        self.teks_deskripsi.grid(row=2, column=1, sticky="ew", pady=3)

        ttk.Label(form, text="Tanggal (YYYY-MM-DD)").grid(
            row=3, column=0, sticky="w", pady=3)
        self.var_tanggal = tk.StringVar(value=date.today().isoformat())
        ttk.Entry(form, textvariable=self.var_tanggal).grid(
            row=3, column=1, sticky="ew", pady=3)

        tombol = ttk.Frame(form)
        tombol.grid(row=4, column=1, sticky="e", pady=(8, 0))
        ttk.Button(tombol, text="Bersihkan", command=self.bersihkan).pack(
            side="left", padx=4)
        ttk.Button(tombol, text="Kirim Laporan", command=self.simpan).pack(side="left")

        ttk.Label(self, text="Daftar laporan yang sudah masuk (klik judul kolom "
                             "untuk mengurutkan, double-click untuk detail):",
                  padding=(0, 10, 0, 5)).pack(side="top", anchor="w")
        self.tabel = TabelLaporan(self, service, dengan_filter=False)
        self.tabel.pack(side="top", fill="both", expand=True)

    def bersihkan(self):
        """Mengosongkan semua isian form dan mengembalikan tanggal ke hari ini."""
        self.var_jenis.set("")
        self.var_lokasi.set("")
        self.teks_deskripsi.delete("1.0", "end")
        self.var_tanggal.set(date.today().isoformat())

    def simpan(self):
        """Mengambil isian form dan menyimpannya lewat service.

        Jika validasi gagal, pesan error ditampilkan dan isian dipertahankan
        agar pengguna bisa memperbaikinya.
        """
        try:
            baru = self.service.tambah(
                self.var_jenis.get().strip(),
                self.var_lokasi.get().strip(),
                self.teks_deskripsi.get("1.0", "end").strip(),
                self.var_tanggal.get().strip(),
            )
        except (ValueError, AssertionError, OSError) as e:
            messagebox.showerror("Gagal menyimpan", str(e))
            return
        messagebox.showinfo("Berhasil", f"Laporan {baru.id} berhasil dikirim.")
        self.bersihkan()
        self.setelah_simpan()


class TabPetugas(ttk.Frame):
    """Tab untuk petugas: dikunci PIN, lalu bisa mengelola laporan.

    Attributes:
        service (LaporanService): Sumber data dan logika.
        terbuka (bool): True jika petugas sudah memasukkan PIN yang benar.
        tabel (TabelLaporan): Tabel lengkap dengan filter status.
    """

    def __init__(self, induk, service):
        """Membangun layar kunci (PIN) dan layar kelola (awalnya tersembunyi).

        Args:
            induk: Widget induk (Notebook).
            service (LaporanService): Service yang sudah memuat data.
        """
        super().__init__(induk, padding=10)
        self.service = service
        self.terbuka = False
        self.var_pin = tk.StringVar()
        self.var_status_baru = tk.StringVar(value=STATUS_VALID[1])

        self._buat_layar_kunci()
        self._buat_layar_kelola()
        self.bingkai_kunci.pack(fill="both", expand=True)

    def _buat_layar_kunci(self):
        """Membuat layar login PIN."""
        self.bingkai_kunci = ttk.Frame(self)
        kotak = ttk.LabelFrame(self.bingkai_kunci, text="Login Petugas", padding=20)
        kotak.pack(expand=True)  # tanpa fill: kotak berada di tengah

        ttk.Label(kotak, text="Masukkan PIN petugas untuk mengelola laporan.").pack(
            pady=(0, 10))
        entri = ttk.Entry(kotak, textvariable=self.var_pin, show="*", width=20)
        entri.pack(pady=5)
        entri.bind("<Return>", lambda e: self.masuk())
        ttk.Button(kotak, text="Masuk", command=self.masuk).pack(pady=(5, 0))

    def _buat_layar_kelola(self):
        """Membuat layar kelola: tabel, tombol aksi, dan grafik ringkasan."""
        self.bingkai_kelola = ttk.Frame(self)

        # Panel bawah dibuat sebelum tabel agar tidak tertutup tabel
        bawah = ttk.Frame(self.bingkai_kelola, padding=(0, 8, 0, 0))
        bawah.pack(side="bottom", fill="x")

        aksi = ttk.LabelFrame(bawah, text="Aksi Petugas", padding=8)
        aksi.pack(side="left", fill="y")
        ttk.Label(aksi, text="Ubah status terpilih ke:").grid(
            row=0, column=0, padx=3, pady=3, sticky="w")
        ttk.Combobox(aksi, textvariable=self.var_status_baru, values=STATUS_VALID,
                     state="readonly", width=10).grid(row=0, column=1, padx=3, pady=3)
        ttk.Button(aksi, text="Terapkan", command=self.ubah_status).grid(
            row=0, column=2, padx=3, pady=3)
        ttk.Button(aksi, text="Hapus Terpilih", command=self.hapus).grid(
            row=1, column=0, padx=3, pady=3, sticky="w")
        ttk.Button(aksi, text="Kunci Kembali", command=self.kunci).grid(
            row=1, column=2, padx=3, pady=3)

        ringkasan = ttk.LabelFrame(bawah, text="Ringkasan Status", padding=8)
        ringkasan.pack(side="right")
        self.canvas = tk.Canvas(ringkasan, width=320, height=100,
                                bg="white", highlightthickness=0)
        self.canvas.pack()

        self.tabel = TabelLaporan(self.bingkai_kelola, self.service, dengan_filter=True)
        self.tabel.pack(side="top", fill="both", expand=True)

    def masuk(self):
        """Memeriksa PIN; jika benar, membuka layar kelola."""
        if self.var_pin.get() != PIN_PETUGAS:
            messagebox.showerror("PIN salah", "PIN yang dimasukkan tidak sesuai.")
            self.var_pin.set("")
            return
        self.var_pin.set("")
        self.terbuka = True
        self.bingkai_kunci.pack_forget()
        self.bingkai_kelola.pack(fill="both", expand=True)
        self.segarkan()

    def kunci(self):
        """Mengunci kembali tab petugas dan kembali ke layar PIN."""
        if not self.terbuka:
            return
        self.terbuka = False
        self.bingkai_kelola.pack_forget()
        self.bingkai_kunci.pack(fill="both", expand=True)

    def segarkan(self):
        """Menyegarkan tabel dan grafik (hanya jika sedang terbuka)."""
        if not self.terbuka:
            return
        self.tabel.segarkan()
        self._gambar_ringkasan()

    def _gambar_ringkasan(self):
        """Menggambar grafik batang jumlah laporan per status di Canvas."""
        c = self.canvas
        c.delete("all")
        ringkas = self.service.ringkasan()
        maks = max(ringkas.values()) or 1  # hindari pembagian dengan nol

        for i, (status, jumlah) in enumerate(ringkas.items()):
            y = 10 + i * 30
            panjang = 180 * jumlah / maks
            c.create_text(5, y + 10, text=status, anchor="w", fill="black")
            c.create_rectangle(75, y, 75 + panjang, y + 20,
                               fill=WARNA_BATANG[status], outline="")
            c.create_text(75 + panjang + 6, y + 10, text=str(jumlah),
                          anchor="w", fill="black")

    def ubah_status(self):
        """Mengubah status laporan terpilih sesuai pilihan di combobox."""
        id_laporan = self.tabel.id_terpilih()
        if id_laporan is None:
            return
        try:
            self.service.ubah_status(id_laporan, self.var_status_baru.get())
        except (ValueError, OSError) as e:
            messagebox.showerror("Gagal mengubah status", str(e))
            return
        self.segarkan()

    def hapus(self):
        """Menghapus laporan terpilih setelah petugas mengonfirmasi."""
        id_laporan = self.tabel.id_terpilih()
        if id_laporan is None:
            return
        if not messagebox.askyesno("Konfirmasi", f"Hapus laporan {id_laporan}?"):
            return
        try:
            self.service.hapus(id_laporan)
        except (ValueError, OSError) as e:
            messagebox.showerror("Gagal menghapus", str(e))
            return
        self.segarkan()


class AplikasiLaporYuk(tk.Tk):
    """Jendela utama aplikasi LaporYuk berisi dua tab.

    Attributes:
        service (LaporanService): Sumber data dan logika.
        notebook (ttk.Notebook): Wadah tab.
        tab_lapor (TabLapor): Tab user.
        tab_petugas (TabPetugas): Tab petugas.
    """

    def __init__(self, service):
        """Membangun menu, notebook, dan kedua tab.

        Args:
            service (LaporanService): Service yang sudah memuat data.
        """
        super().__init__()
        self.service = service

        self.title("LaporYuk - Pelaporan Kerusakan Fasilitas Kampus")
        self.geometry("1020x680")
        self.minsize(900, 600)

        self._buat_menu()

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=8)

        self.tab_lapor = TabLapor(self.notebook, service, self.segarkan_semua)
        self.tab_petugas = TabPetugas(self.notebook, service)
        self.notebook.add(self.tab_lapor, text="  Lapor (User)  ")
        self.notebook.add(self.tab_petugas, text="  Kelola (Petugas)  ")

        # Keluar dari tab petugas -> otomatis terkunci lagi
        self.notebook.bind("<<NotebookTabChanged>>", self._tab_berganti)

        if self.service.peringatan:
            self.after(200, self._tampilkan_peringatan)

    def _buat_menu(self):
        """Membuat menu bar: File dan Bantuan."""
        bar = tk.Menu(self)

        menu_file = tk.Menu(bar, tearoff=False)
        menu_file.add_command(label="Muat ulang data", command=self.muat_ulang)
        menu_file.add_separator()
        menu_file.add_command(label="Keluar", command=self.destroy)
        bar.add_cascade(label="File", menu=menu_file)

        menu_bantuan = tk.Menu(bar, tearoff=False)
        menu_bantuan.add_command(label="Tentang", command=self.tentang)
        bar.add_cascade(label="Bantuan", menu=menu_bantuan)

        self.config(menu=bar)

    def _tab_berganti(self, event):
        """Mengunci tab petugas jika pengguna berpindah ke tab lain."""
        if self.notebook.select() != str(self.tab_petugas):
            self.tab_petugas.kunci()

    def segarkan_semua(self):
        """Menyegarkan tabel di kedua tab (dipanggil setelah data berubah)."""
        self.tab_lapor.tabel.segarkan()
        self.tab_petugas.segarkan()

    def muat_ulang(self):
        """Membaca ulang file CSV dan menyegarkan kedua tab."""
        self.service.muat()
        self.segarkan_semua()
        if self.service.peringatan:
            self._tampilkan_peringatan()

    def _tampilkan_peringatan(self):
        """Menampilkan masalah yang ditemukan saat membaca file (maks 10)."""
        pesan = "\n".join(self.service.peringatan[:10])
        messagebox.showwarning("Peringatan saat memuat data", pesan)

    def tentang(self):
        """Menampilkan informasi singkat tentang aplikasi."""
        messagebox.showinfo(
            "Tentang LaporYuk",
            "LaporYuk\nSistem pelaporan kerusakan fasilitas kampus.\n"
            "UAS Pemrograman Terstruktur (Python).",
        )