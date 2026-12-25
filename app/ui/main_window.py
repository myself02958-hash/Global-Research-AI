from __future__ import annotations
import logging
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
 QMainWindow,QDialog,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QLineEdit,
 QTextEdit,QListWidget,QListWidgetItem,QMessageBox,QStackedWidget,QFrame,
 QFormLayout,QComboBox,QProgressBar,QTableWidget,QTableWidgetItem,QHeaderView
)
from app.core.database import initialize_database,create_project,list_projects,get_project,save_papers,list_papers
from app.core.settings import load_settings
from app.plugins.registry import build_default_registry
from app.research.literature_search import search_medical_literature
from app.research.access_analyzer import analyze_papers
from app.research.license_refresh import refresh_project_licenses
from app.research.pdf_collector import download_open_access_pdf, project_pdf_dir, safe_filename

log=logging.getLogger(__name__)

class SearchWorker(QThread):
    completed=Signal(object,object)
    def __init__(self,query,limit,project_context=None):
        super().__init__()
        self.query=query
        self.limit=limit
        self.project_context=dict(project_context) if project_context else {}
    def run(self):
        try:
            papers,errors=search_medical_literature(
                self.query,
                self.limit,
                project_context=self.project_context
            )
        except Exception as exc:
            log.exception("Literature search failed")
            papers,errors=[],[str(exc)]
        self.completed.emit(papers,errors)

class PdfDownloadWorker(QThread):
    progress = Signal(object)
    completed = Signal(object)

    def __init__(self, papers, project_id):
        super().__init__()
        self.papers = papers
        self.project_id = project_id

    def run(self):
        results = []
        total = len(self.papers)

        for index, paper in enumerate(self.papers, start=1):
            result = download_open_access_pdf(paper, self.project_id)
            result["title"] = paper.get("title", "Untitled")
            results.append(result)
            self.progress.emit({
                "current": index,
                "total": total,
                "title": result["title"],
                "status": result["status"]
            })

        self.completed.emit(results)


class LicenseRefreshWorker(QThread):
    completed = Signal(object)

    def __init__(self, project_id):
        super().__init__()
        self.project_id = project_id

    def run(self):
        try:
            result = refresh_project_licenses(self.project_id)
        except Exception as exc:
            result = {
                "total": 0,
                "checked": 0,
                "updated": 0,
                "errors": [str(exc)],
            }
        self.completed.emit(result)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        initialize_database(); self.settings=load_settings()
        self.plugins=build_default_registry(); self.worker=None
        self.setWindowTitle("Global Research AI — Medical Research Workspace")
        self.resize(1180,760); self.setMinimumSize(960,640)
        self.build_ui(); self.refresh_projects(); self.refresh_library()

    def build_ui(self):
        central=QWidget(); outer=QHBoxLayout(central); outer.setContentsMargins(0,0,0,0); outer.setSpacing(0)
        side=QFrame(); side.setObjectName("sidebar"); side.setFixedWidth(235); sl=QVBoxLayout(side)
        brand=QLabel("GLOBAL\\nRESEARCH AI"); brand.setObjectName("brand"); sl.addWidget(brand)
        tag=QLabel("MEDICAL RESEARCH WORKSPACE"); tag.setObjectName("sidebar_sub"); sl.addWidget(tag)
        self.nav=QListWidget(); self.nav.addItems(["Dashboard","New Research Project","My Projects","Global Literature Search","My Research Library","Modules","Paper Access Analyzer","PDF Collection"])
        self.nav.currentRowChanged.connect(self.change_page); sl.addWidget(self.nav,1)
        self.pages=QStackedWidget()
        self.pages.addWidget(self.dashboard()); self.pages.addWidget(self.new_project())
        self.pages.addWidget(self.projects_page()); self.pages.addWidget(self.search_page())
        self.pages.addWidget(self.library_page()); self.pages.addWidget(self.modules_page())
        self.pages.addWidget(self.access_analyzer_page())
        self.pages.addWidget(self.pdf_collection_page())
        outer.addWidget(side); outer.addWidget(self.pages,1); self.setCentralWidget(central)
        self.setStyleSheet("""
        QMainWindow{background:#f3f6fb} #sidebar{background:#14243a}
        #brand{color:white;font-size:25px;font-weight:800;padding:22px 16px 8px}
        #sidebar_sub{color:#9fb1c8;font-size:10px;padding:0 18px 12px}
        QListWidget{background:transparent;color:#d8e2ef;border:0;padding:8px}
        QListWidget::item{padding:14px 12px;border-radius:7px}
        QListWidget::item:selected{background:#294766;color:white}
        QLabel#page_title{color:#152b45;font-size:26px;font-weight:700}
        QLabel#muted{color:#66778c}
        QFrame#panel{background:white;border:1px solid #e0e7f0;border-radius:12px}
        QLineEdit,QTextEdit,QComboBox{background:white;border:1px solid #cbd5e1;border-radius:7px;padding:9px;color:#172b43}
        QPushButton{background:#1769aa;color:white;border:0;border-radius:7px;padding:10px 16px;font-weight:600}
        QPushButton#secondary{background:#e6edf5;color:#19334f}
        QTableWidget{
    background:#ffffff;
    color:#172b43;
    alternate-background-color:#f1f5f9;
    border:1px solid #cbd5e1;
    gridline-color:#dce5ef;
    selection-background-color:#1769aa;
    selection-color:#ffffff;
}
QTableWidget::item{
    color:#172b43;
    padding:7px;
}
QHeaderView::section{
    background:#e2eaf3;
    color:#173451;
    font-weight:700;
    padding:9px;
    border:1px solid #cbd5e1;
}
        """)

    def shell(self,title,subtitle):
        page=QWidget(); layout=QVBoxLayout(page); layout.setContentsMargins(30,26,30,26); layout.setSpacing(14)
        t=QLabel(title); t.setObjectName("page_title"); layout.addWidget(t)
        s=QLabel(subtitle); s.setObjectName("muted"); layout.addWidget(s)
        return page,layout

    def dashboard(self):
        p,l=self.shell("Research Dashboard","Build a medical evidence library from public scholarly databases.")
        box=QFrame(); box.setObjectName("panel"); b=QVBoxLayout(box)
        h=QLabel("Welcome to Global Research AI"); h.setStyleSheet("font-size:21px;font-weight:700;color:#173451")
        b.addWidget(h); b.addWidget(QLabel("Phase 2 enables live metadata discovery from Europe PMC and PubMed. Search records are saved to your selected project."))
        l.addWidget(box); btn=QPushButton("＋ Create New Research Project"); btn.clicked.connect(lambda:self.nav.setCurrentRow(1))
        l.addWidget(btn,alignment=Qt.AlignLeft); l.addStretch(); return p

    def new_project(self):
        p,l=self.shell("New Research Project","Enter your topic, aim and objectives.")
        box=QFrame(); box.setObjectName("panel"); f=QFormLayout(box); f.setContentsMargins(20,20,20,20); f.setSpacing(12)
        self.title_in=QLineEdit(); self.topic_in=QTextEdit(); self.topic_in.setFixedHeight(80)
        self.aim_in=QTextEdit(); self.aim_in.setFixedHeight(65); self.obj_in=QTextEdit(); self.obj_in.setFixedHeight(85)
        self.keys_in=QLineEdit()
        f.addRow("Project title *",self.title_in); f.addRow("Research topic *",self.topic_in)
        f.addRow("Aim",self.aim_in); f.addRow("Objectives",self.obj_in); f.addRow("Keywords",self.keys_in)
        l.addWidget(box); btn=QPushButton("Save Research Project"); btn.clicked.connect(self.save_project)
        l.addWidget(btn,alignment=Qt.AlignLeft); l.addStretch(); return p

    def projects_page(self):
        p,l=self.shell("My Projects","Saved research projects.")
        self.project_list=QListWidget(); l.addWidget(self.project_list)
        btn=QPushButton("Refresh"); btn.setObjectName("secondary"); btn.clicked.connect(self.refresh_projects)
        l.addWidget(btn,alignment=Qt.AlignLeft); return p

    def search_page(self):
        p,l=self.shell("Global Medical Literature Search","Search public records. 100 papers is a target, not a guaranteed result count.")
        box=QFrame(); box.setObjectName("panel"); f=QFormLayout(box); f.setContentsMargins(18,18,18,18)
        self.project_combo=QComboBox(); self.query_in=QLineEdit(); self.query_in.setPlaceholderText("e.g. nanoparticle drug delivery AND cancer")
        self.limit_combo=QComboBox(); self.limit_combo.addItems(["100","200","500","1000"])
        f.addRow("Save results to project",self.project_combo); f.addRow("Medical search query",self.query_in); f.addRow("Open Access target / maximum records",self.limit_combo)
        l.addWidget(box)
        row=QHBoxLayout(); self.search_btn=QPushButton("Search Medical Literature"); self.search_btn.clicked.connect(self.search)
        self.status=QLabel("Ready"); self.status.setObjectName("muted"); row.addWidget(self.search_btn); row.addWidget(self.status,1); l.addLayout(row)
        self.progress=QProgressBar(); self.progress.setRange(0,0); self.progress.hide(); l.addWidget(self.progress)

        priority_row=QHBoxLayout()
        priority_row.addWidget(QLabel("Filter by Priority:"))
        self.search_priority_combo=QComboBox()
        self.search_priority_combo.addItem("All Priorities","ALL")
        self.search_priority_combo.addItem("High Priority","High")
        self.search_priority_combo.addItem("Medium Priority","Medium")
        self.search_priority_combo.addItem("Low Priority","Low")
        self.search_priority_combo.currentIndexChanged.connect(self.apply_search_priority_filter)
        priority_row.addWidget(self.search_priority_combo)
        priority_row.addStretch(1)
        l.addLayout(priority_row)

        self.search_papers=[]
        self.search_inserted=0

        self.table=QTableWidget(0,9)
        self.table.setHorizontalHeaderLabels(
            ["Source","Year","Title","Journal","DOI","OA status",
             "Relevance Category","Score","Priority"]
        )
        self.table.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch); self.table.setSelectionBehavior(QTableWidget.SelectRows)
        l.addWidget(self.table,1); self.count_label=QLabel("No search performed yet."); self.count_label.setObjectName("muted"); l.addWidget(self.count_label)
        return p


    def library_page(self):
        p,l=self.shell("My Research Library","Browse research papers saved in your projects.")
        box=QFrame(); box.setObjectName("panel"); row=QHBoxLayout(box)

        row.addWidget(QLabel("Select research project:"))
        self.library_project_combo=QComboBox()
        self.library_project_combo.currentIndexChanged.connect(self.refresh_library)
        row.addWidget(self.library_project_combo,1)

        row.addWidget(QLabel("Category:"))
        self.library_category_combo=QComboBox()
        self.library_category_combo.addItem("All Categories","ALL")
        self.library_category_combo.currentIndexChanged.connect(self.apply_library_filters)
        row.addWidget(self.library_category_combo)

        row.addWidget(QLabel("Access:"))
        self.library_access_combo=QComboBox()
        self.library_access_combo.addItem("All Access Types","ALL")
        self.library_access_combo.addItem("Open Access","OPEN")
        self.library_access_combo.addItem("Access Unknown","UNKNOWN")
        self.library_access_combo.currentIndexChanged.connect(self.apply_library_filters)
        row.addWidget(self.library_access_combo)

        row.addWidget(QLabel("Priority:"))
        self.library_priority_combo=QComboBox()
        self.library_priority_combo.addItem("All Priorities","ALL")
        self.library_priority_combo.addItem("High Priority","High")
        self.library_priority_combo.addItem("Medium Priority","Medium")
        self.library_priority_combo.addItem("Low Priority","Low")
        self.library_priority_combo.currentIndexChanged.connect(self.apply_library_filters)
        row.addWidget(self.library_priority_combo)

        btn=QPushButton("Refresh"); btn.setObjectName("secondary")
        btn.clicked.connect(self.refresh_library)
        row.addWidget(btn)
        l.addWidget(box)

        self.library_table=QTableWidget(0,9)
        self.library_table.setHorizontalHeaderLabels(
            ["Source","Year","Title","Authors","Journal","DOI",
             "Relevance Category","Score","Priority"]
        )
        self.library_table.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch)
        self.library_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.library_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.library_table.setAlternatingRowColors(True)
        self.library_table.verticalHeader().setDefaultSectionSize(34)
        self.library_table.setWordWrap(False)
        self.library_table.cellDoubleClicked.connect(self.show_paper_details)
        self.library_papers = []
        self.library_display_papers = []
        l.addWidget(self.library_table,1)

        self.library_count=QLabel("Select a project to view saved papers.")
        self.library_count.setObjectName("muted")
        l.addWidget(self.library_count)
        return p

    def refresh_library(self):
        if not hasattr(self,"library_project_combo"):
            return

        old=self.library_project_combo.currentData()
        self.library_project_combo.blockSignals(True)
        self.library_project_combo.clear()

        for project in list_projects():
            self.library_project_combo.addItem(
                f"#{project['id']} - {project['title']}", project["id"]
            )

        idx=self.library_project_combo.findData(old)
        if idx>=0:
            self.library_project_combo.setCurrentIndex(idx)

        self.library_project_combo.blockSignals(False)

        project_id=self.library_project_combo.currentData()
        if not project_id:
            self.library_papers=[]
            self.library_display_papers=[]
            self.library_table.setRowCount(0)
            self.library_category_combo.blockSignals(True)
            self.library_category_combo.clear()
            self.library_category_combo.addItem("All Categories","ALL")
            self.library_category_combo.blockSignals(False)
            self.library_count.setText("No research projects found.")
            return

        self.library_papers=list_papers(int(project_id))

        self.library_category_combo.blockSignals(True)
        self.library_category_combo.clear()
        self.library_category_combo.addItem("All Categories","ALL")

        categories=sorted({
            paper["relevance_category"] or "Unclassified"
            for paper in self.library_papers
        })
        for category in categories:
            self.library_category_combo.addItem(category,category)

        self.library_category_combo.blockSignals(False)
        self.apply_library_filters()

    def apply_library_filters(self, *args):
        if not hasattr(self,"library_table"):
            return

        category=self.library_category_combo.currentData()
        access=self.library_access_combo.currentData()
        priority=self.library_priority_combo.currentData()

        filtered=[]
        for paper in self.library_papers:
            paper_category=paper["relevance_category"] or "Unclassified"
            is_open=bool(paper["is_open_access"])

            category_match=(not category or category=="ALL" or paper_category==category)
            access_match=(
                not access or access=="ALL"
                or (access=="OPEN" and is_open)
                or (access=="UNKNOWN" and not is_open)
            )

            paper_priority=paper["relevance_priority"] or "Low"
            priority_match=(
                not priority or priority=="ALL"
                or paper_priority==priority
            )

            if category_match and access_match and priority_match:
                filtered.append(paper)

        # Best Match First: highest relevance score appears at the top.
        filtered.sort(
            key=lambda paper: int(paper["relevance_score"] or 0),
            reverse=True
        )

        self.library_display_papers=filtered
        self.library_table.setRowCount(len(filtered))

        for r,paper in enumerate(filtered):
            values=[
                paper["source"], paper["pub_year"], paper["title"],
                paper["authors"], paper["journal"], paper["doi"],
                paper["relevance_category"] or "Unclassified",
                paper["relevance_score"] or 0,
                paper["relevance_priority"] or "Low"
            ]
            for c,value in enumerate(values):
                cell=QTableWidgetItem(str(value or ""))
                cell.setToolTip(str(value or ""))
                self.library_table.setItem(r,c,cell)

        category_label=category if category and category!="ALL" else "All Categories"
        access_labels={
            "ALL": "All Access Types",
            "OPEN": "Open Access",
            "UNKNOWN": "Access Unknown"
        }
        access_label=access_labels.get(access,"All Access Types")
        priority_label=(
            "All Priorities" if not priority or priority=="ALL"
            else priority + " Priority"
        )

        self.library_count.setText(
            f"Showing {len(filtered)} of {len(self.library_papers)} papers | "
            f"{category_label} | {access_label} | {priority_label}"
        )

    def show_paper_details(self, row, column):
        if row < 0 or row >= len(self.library_display_papers):
            return

        paper = self.library_display_papers[row]
        fields = [
            ("Title", "title"),
            ("Authors", "authors"),
            ("Journal", "journal"),
            ("Publication Year", "pub_year"),
            ("Source", "source"),
            ("DOI", "doi"),
            ("Abstract", "abstract"),
            ("Open Access PDF", "pdf_url"),
            ("Article Page", "landing_url"),
        ]

        lines = []
        for label, key in fields:
            value = paper[key] if key in paper.keys() else ""
            lines.append(f"{label}:\\n{value or 'Not available'}\\n")

        dialog = QDialog(self)
        dialog.setWindowTitle("Research Paper Details")
        dialog.resize(850, 650)

        layout = QVBoxLayout(dialog)
        details = QTextEdit()
        details.setReadOnly(True)
        details.setPlainText("\\n".join(lines))
        layout.addWidget(details)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(dialog.accept)
        layout.addWidget(close_btn)

        dialog.exec()

    def access_analyzer_page(self):
        p,l=self.shell(
            "Paper Access & Source Analyzer",
            "Classify saved papers using available access metadata."
        )

        box=QFrame()
        box.setObjectName("panel")
        row=QHBoxLayout(box)
        row.addWidget(QLabel("Select research project:"))

        self.access_project_combo=QComboBox()
        self.access_project_combo.currentIndexChanged.connect(
            self.refresh_access_analyzer
        )
        row.addWidget(self.access_project_combo,1)

        btn=QPushButton("Analyze Papers")
        btn.clicked.connect(self.refresh_access_analyzer)
        row.addWidget(btn)

        self.license_refresh_btn = QPushButton("Refresh License Metadata")
        self.license_refresh_btn.clicked.connect(self.start_license_refresh)
        row.addWidget(self.license_refresh_btn)

        l.addWidget(box)

        self.access_summary=QLabel("Select a project and analyze its papers.")
        self.access_summary.setObjectName("muted")
        l.addWidget(self.access_summary)

        self.access_table=QTableWidget(0,8)
        self.access_table.setHorizontalHeaderLabels(
            ["Paper Title","Access Status","License","License Status",
             "Year","DOI","PDF URL","Article Page"]
        )
        self.access_table.horizontalHeader().setSectionResizeMode(
            0,QHeaderView.Stretch
        )
        self.access_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.access_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.access_table.setAlternatingRowColors(True)
        self.access_table.setWordWrap(False)
        l.addWidget(self.access_table,1)

        return p

    def start_license_refresh(self):
        project_id = self.access_project_combo.currentData()

        if not project_id:
            QMessageBox.information(
                self, "No Project", "Please select a research project first."
            )
            return

        if hasattr(self, "license_refresh_worker") and self.license_refresh_worker.isRunning():
            return

        self.license_refresh_btn.setEnabled(False)
        self.access_summary.setText(
            "Refreshing source-reported license metadata. Please wait..."
        )

        self.license_refresh_worker = LicenseRefreshWorker(int(project_id))
        self.license_refresh_worker.completed.connect(self.license_refresh_done)
        self.license_refresh_worker.start()

    def license_refresh_done(self, result):
        self.license_refresh_btn.setEnabled(True)
        self.refresh_access_analyzer()

        message = (
            f"Refresh complete | Papers: {result.get('total', 0)} | "
            f"Checked: {result.get('checked', 0)} | "
            f"Database rows updated: {result.get('updated', 0)} | "
            f"Errors: {len(result.get('errors', []))}"
        )

        errors = result.get("errors", [])
        if errors:
            message += " | First error: " + str(errors[0])[:180]

        self.access_summary.setText(message)

    def refresh_access_analyzer(self):
        if not hasattr(self,"access_project_combo"):
            return

        old=self.access_project_combo.currentData()
        self.access_project_combo.blockSignals(True)
        self.access_project_combo.clear()

        for project in list_projects():
            self.access_project_combo.addItem(
                f"#{project['id']} - {project['title']}",
                project["id"]
            )

        idx=self.access_project_combo.findData(old)
        if idx>=0:
            self.access_project_combo.setCurrentIndex(idx)

        self.access_project_combo.blockSignals(False)

        project_id=self.access_project_combo.currentData()
        if not project_id:
            self.access_table.setRowCount(0)
            self.access_summary.setText("No research projects found.")
            return

        papers=list_papers(int(project_id))
        results=analyze_papers(papers)

        self.access_table.setRowCount(len(results))

        counts={
            "Open Access":0,
            "PDF Found - Access Review Required":0,
            "Access Status Unknown":0
        }

        for r,result in enumerate(results):
            status=result["status"]
            counts[status]=counts.get(status,0)+1

            paper=papers[r]
            values=[
                result["title"],
                status,
                result.get("license", "Not reported"),
                result.get("license_status", "License Not Reported"),
                str(paper["pub_year"] or ""),
                str(paper["doi"] or ""),
                result["pdf_url"],
                result["landing_url"]
            ]

            for c,value in enumerate(values):
                cell=QTableWidgetItem(str(value or ""))
                cell.setToolTip(str(value or ""))
                self.access_table.setItem(r,c,cell)

        self.access_summary.setText(
            f"Total: {len(results)} | "
            f"Open Access: {counts['Open Access']} | "
            f"PDF Found - Access Review Required: "
            f"{counts['PDF Found - Access Review Required']} | "
            f"Access Status Unknown: {counts['Access Status Unknown']}"
        )

    def pdf_collection_page(self):
        p,l=self.shell(
            "PDF Collection",
            "Collect available Open Access PDFs into project-wise folders."
        )

        box=QFrame()
        box.setObjectName("panel")
        row=QHBoxLayout(box)
        row.addWidget(QLabel("Select research project:"))

        self.pdf_project_combo=QComboBox()
        self.pdf_project_combo.currentIndexChanged.connect(
            self.refresh_pdf_collection
        )
        row.addWidget(self.pdf_project_combo,1)

        refresh_btn=QPushButton("Refresh Papers")
        refresh_btn.setObjectName("secondary")
        refresh_btn.clicked.connect(self.refresh_pdf_collection)
        row.addWidget(refresh_btn)
        l.addWidget(box)

        self.pdf_summary=QLabel("Select a project to view eligible papers.")
        self.pdf_summary.setObjectName("muted")
        l.addWidget(self.pdf_summary)

        self.pdf_table=QTableWidget(0,4)
        self.pdf_table.setHorizontalHeaderLabels(
            ["Paper Title","Year","Source","PDF URL"]
        )
        self.pdf_table.horizontalHeader().setSectionResizeMode(
            0,QHeaderView.Stretch
        )
        self.pdf_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.pdf_table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.pdf_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.pdf_table.setAlternatingRowColors(True)
        self.pdf_table.setWordWrap(False)
        l.addWidget(self.pdf_table,1)

        actions=QHBoxLayout()

        self.pdf_download_btn=QPushButton("Download Selected PDFs")
        self.pdf_download_btn.clicked.connect(self.download_selected_pdfs)
        actions.addWidget(self.pdf_download_btn)

        folder_btn=QPushButton("Open Project PDF Folder")
        folder_btn.setObjectName("secondary")
        folder_btn.clicked.connect(self.open_project_pdf_folder)
        actions.addWidget(folder_btn)

        l.addLayout(actions)

        self.pdf_progress=QProgressBar()
        self.pdf_progress.setRange(0,100)
        self.pdf_progress.setValue(0)
        l.addWidget(self.pdf_progress)

        self.pdf_status=QLabel("Ready.")
        self.pdf_status.setObjectName("muted")
        l.addWidget(self.pdf_status)

        self.pdf_papers=[]
        self.pdf_worker=None
        return p

    def refresh_pdf_collection(self):
        if not hasattr(self,"pdf_project_combo"):
            return

        old=self.pdf_project_combo.currentData()
        self.pdf_project_combo.blockSignals(True)
        self.pdf_project_combo.clear()

        for project in list_projects():
            self.pdf_project_combo.addItem(
                f"#{project['id']} - {project['title']}",
                project["id"]
            )

        idx=self.pdf_project_combo.findData(old)
        if idx>=0:
            self.pdf_project_combo.setCurrentIndex(idx)

        self.pdf_project_combo.blockSignals(False)

        project_id=self.pdf_project_combo.currentData()
        if not project_id:
            self.pdf_papers=[]
            self.pdf_table.setRowCount(0)
            self.pdf_summary.setText("No research projects found.")
            return

        papers=list_papers(int(project_id))
        self.pdf_papers=[
            dict(paper) for paper in papers
            if bool(paper["is_open_access"]) and
            str(paper["pdf_url"] or "").strip()
        ]

        self.pdf_table.setRowCount(len(self.pdf_papers))

        for r,paper in enumerate(self.pdf_papers):
            values=[
                paper["title"],
                paper["pub_year"],
                paper["source"],
                paper["pdf_url"]
            ]
            for c,value in enumerate(values):
                cell=QTableWidgetItem(str(value or ""))
                cell.setToolTip(str(value or ""))
                self.pdf_table.setItem(r,c,cell)

        self.pdf_summary.setText(
            f"{len(self.pdf_papers)} papers marked Open Access "
            "with a PDF link. Select rows to download."
        )

    def download_selected_pdfs(self):
        if self.pdf_worker is not None and self.pdf_worker.isRunning():
            QMessageBox.information(
                self,"Download in progress","Please wait for the current download."
            )
            return

        project_id=self.pdf_project_combo.currentData()
        if not project_id:
            QMessageBox.warning(self,"No project","Please select a research project.")
            return

        rows=sorted({
            index.row() for index in self.pdf_table.selectedIndexes()
        })

        if not rows:
            QMessageBox.information(
                self,"Select papers","Select one or more paper rows first."
            )
            return

        selected=[self.pdf_papers[r] for r in rows]

        self.pdf_download_btn.setEnabled(False)
        self.pdf_progress.setRange(0,len(selected))
        self.pdf_progress.setValue(0)
        self.pdf_status.setText("Starting PDF downloads...")

        self.pdf_worker=PdfDownloadWorker(selected,int(project_id))
        self.pdf_worker.progress.connect(self.pdf_download_progress)
        self.pdf_worker.completed.connect(self.pdf_download_done)
        self.pdf_worker.start()

    def pdf_download_progress(self, info):
        self.pdf_progress.setValue(info["current"])
        self.pdf_status.setText(
            f'{info["current"]}/{info["total"]}: '
            f'{info["title"]} ? {info["status"]}'
        )

    def pdf_download_done(self, results):
        self.pdf_download_btn.setEnabled(True)

        downloaded = sum(1 for x in results if x.get("status") == "DOWNLOADED")
        existing = sum(1 for x in results if x.get("status") == "ALREADY_EXISTS")
        failed = sum(1 for x in results if x.get("status") in ("ERROR", "REJECTED"))
        skipped = sum(1 for x in results if x.get("status") == "SKIPPED")

        details = []
        for item in results:
            title = str(item.get("title") or "Untitled")
            status = str(item.get("status") or "UNKNOWN")
            message = str(item.get("message") or "").strip()
            line = f"{status}: {title}"
            if message:
                line += f"\n  {message}"
            details.append(line)

        summary = (
            f"Downloaded: {downloaded}\n"
            f"Already existed: {existing}\n"
            f"Failed: {failed}\n"
            f"Skipped: {skipped}"
        )
        detail_text = "\n\n".join(details) if details else "No paper results returned."

        self.pdf_status.setText(
            f"Finished | Downloaded: {downloaded} | "
            f"Already existed: {existing} | Failed: {failed} | Skipped: {skipped}"
        )

        QMessageBox.information(
            self,
            "PDF Collection Finished",
            summary + "\n\nIndividual paper results:\n\n" + detail_text
        )

    def open_project_pdf_folder(self):
        project_id=self.pdf_project_combo.currentData()
        if not project_id:
            QMessageBox.warning(self,"No project","Please select a project.")
            return

        folder=project_pdf_dir(int(project_id))
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def modules_page(self):
        p,l=self.shell("Modules","Independent modules can be added in future releases.")
        for name,desc in [("Literature Search","Europe PMC and PubMed live search — active"),
                          ("PDF Collection","Legal open-access PDF retrieval — next phase"),
                          ("AI Literature Analysis","Evidence extraction and synthesis — planned"),
                          ("DOCX/PDF Export","Editable manuscript generation — planned")]:
            box=QFrame(); box.setObjectName("panel"); row=QHBoxLayout(box); lab=QVBoxLayout()
            a=QLabel(name); a.setStyleSheet("font-weight:700;color:#173451"); d=QLabel(desc); d.setObjectName("muted")
            lab.addWidget(a); lab.addWidget(d); row.addLayout(lab); l.addWidget(box)
        l.addStretch(); return p

    def change_page(self,i):
        self.pages.setCurrentIndex(i)
        if i==2: self.refresh_projects()
        if i==3: self.refresh_project_combo()
        if i==4: self.refresh_library()
        if i==6: self.refresh_access_analyzer()
        if i==7: self.refresh_pdf_collection()

    def save_project(self):
        title=self.title_in.text().strip(); topic=self.topic_in.toPlainText().strip()
        if not title or not topic:
            QMessageBox.warning(self,"Missing information","Project title and topic are required."); return
        try:
            pid=create_project(title,topic,self.aim_in.toPlainText(),self.obj_in.toPlainText(),self.keys_in.text())
            QMessageBox.information(self,"Saved",f"Project saved. ID: {pid}")
            self.title_in.clear(); self.topic_in.clear(); self.aim_in.clear(); self.obj_in.clear(); self.keys_in.clear()
            self.nav.setCurrentRow(2); self.refresh_projects()
        except Exception as exc:
            log.exception("Project save failed"); QMessageBox.critical(self,"Error",str(exc))

    def refresh_projects(self):
        if not hasattr(self,"project_list"): return
        self.project_list.clear()
        for x in list_projects():
            self.project_list.addItem(QListWidgetItem(f"#{x['id']}  {x['title']}\\nTopic: {x['topic']}\\n{x['created_at']}"))

    def refresh_project_combo(self):
        if not hasattr(self,"project_combo"): return
        old=self.project_combo.currentData(); self.project_combo.clear()
        for x in list_projects(): self.project_combo.addItem(f"#{x['id']} — {x['title']}",x["id"])
        idx=self.project_combo.findData(old)
        if idx>=0: self.project_combo.setCurrentIndex(idx)

    def search(self):
        project_id=self.project_combo.currentData(); query=self.query_in.text().strip()
        if not project_id:
            QMessageBox.warning(self,"Select project","Create a project first."); return
        if not query:
            QMessageBox.warning(self,"Enter query","Enter a medical research topic."); return
        self.search_btn.setEnabled(False); self.progress.show(); self.status.setText("Searching…")
        project = get_project(project_id)
        if project is None:
            QMessageBox.warning(self,"Project unavailable","Selected research project could not be loaded.")
            return

        project_context = dict(project)
        self.worker=SearchWorker(
            query,
            int(self.limit_combo.currentText()),
            project_context
        )
        self.worker.completed.connect(lambda papers,errors:self.search_done(int(project_id),papers,errors))
        self.worker.start()

    def apply_search_priority_filter(self, *args):
        if not hasattr(self, "table") or not hasattr(self, "search_priority_combo"):
            return

        priority = self.search_priority_combo.currentData()
        filtered = [
            paper for paper in self.search_papers
            if not priority or priority == "ALL"
            or (paper.get("relevance_priority") or "Low") == priority
        ]

        self.table.setRowCount(len(filtered))

        for r, paper in enumerate(filtered):
            values = [
                paper.get("source", ""),
                paper.get("year", ""),
                paper.get("title", ""),
                paper.get("journal", ""),
                paper.get("doi", ""),
                "Open Access indicated" if paper.get("open_access") else "Check availability",
                paper.get("relevance_category", "Unclassified"),
                paper.get("relevance_score", 0),
                paper.get("relevance_priority", "Low")
            ]

            for c, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                cell.setToolTip(str(value))
                self.table.setItem(r, c, cell)

        self.count_label.setText(
            f"Showing {len(filtered)} of {len(self.search_papers)} search results; "
            f"{self.search_inserted} newly saved."
        )

    def search_done(self,project_id,papers,errors):
        inserted=save_papers(project_id,papers)
        self.progress.hide(); self.search_btn.setEnabled(True); self.status.setText("Search complete")
        self.search_papers = sorted(
            papers,
            key=lambda p: int(p.get("relevance_score", 0) or 0),
            reverse=True
        )
        self.search_inserted = inserted
        self.apply_search_priority_filter()
        if errors: QMessageBox.warning(self,"Some sources unavailable","\\n".join(errors))
        elif not papers: QMessageBox.information(self,"No results","Try broader or alternative keywords.")




