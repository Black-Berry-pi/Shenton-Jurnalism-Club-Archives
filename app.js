const searchInput = document.querySelector("#search-input");
const yearFilter = document.querySelector("#year-filter");
const issueGrid = document.querySelector("#issue-grid");
const resultsCount = document.querySelector("#results-count");
const emptyState = document.querySelector("#empty-state");
const archiveNotice = document.querySelector("#archive-notice-text");
const serviceStatus = document.querySelector("#service-status");
const loginForm = document.querySelector("#login-form");
const editorSession = document.querySelector("#editor-session");
const editorIdentity = document.querySelector("#editor-identity");
const signoutButton = document.querySelector("#signout-button");
const uploadForm = document.querySelector("#upload-form");
const uploadButton = document.querySelector("#upload-button");
const uploadStatus = document.querySelector("#upload-status");
const maxFileSize = 500 * 1024 * 1024;
const allowedTerms = ["Term 1", "Term 2", "Term 3", "Term 4", "Other"];

let newsletters = [];
let uploadKey = "";

function setArchiveNotice(message, isError = false) {
  archiveNotice.textContent = message;
  archiveNotice.dataset.state = isError ? "error" : "info";
}

function updateYearOptions() {
  const selectedYear = yearFilter.value;
  const years = [...new Set(newsletters.map((issue) => String(issue.year)))].sort(
    (left, right) => Number(right) - Number(left),
  );
  yearFilter.replaceChildren(new Option("All years", "all"));

  for (const year of years) {
    yearFilter.add(new Option(year, year));
  }

  yearFilter.value = years.includes(selectedYear) ? selectedYear : "all";
}

function createIssueCard(issue, index) {
  const article = document.createElement("article");
  article.className = "issue-card";
  article.style.setProperty("--card-index", index);

  const cover = document.createElement("div");
  cover.className = `issue-card__cover issue-card__cover--${(index % 4) + 1}`;

  const school = document.createElement("span");
  school.className = "issue-card__cover-school";
  school.textContent = "SHENTON COLLEGE · NEWSLETTER";

  const term = document.createElement("span");
  term.className = "issue-card__cover-term";
  term.textContent = issue.term;

  const year = document.createElement("span");
  year.className = "issue-card__cover-year";
  year.textContent = String(issue.year);

  const shape = document.createElement("span");
  shape.className = "issue-card__cover-shape";
  shape.setAttribute("aria-hidden", "true");
  cover.append(school, term, year, shape);

  const details = document.createElement("div");
  details.className = "issue-card__details";

  const meta = document.createElement("p");
  meta.className = "issue-card__meta";
  meta.textContent = `${issue.year}  /  ${issue.term}`;

  const title = document.createElement("h3");
  title.textContent = issue.title;

  const description = document.createElement("p");
  description.className = "issue-card__description";
  description.textContent = issue.description || `${issue.term} newsletter`;

  const download = document.createElement("a");
  download.className = "issue-card__download";
  download.href = `/files/${encodeURIComponent(issue.id)}.pdf`;
  download.setAttribute("download", issue.file_name);
  download.textContent = "Download PDF";
  download.setAttribute("aria-label", `Download ${issue.title}, ${issue.year}`);

  details.append(meta, title, description, download);
  article.append(cover, details);
  return article;
}

function renderIssues() {
  const query = searchInput.value.trim().toLocaleLowerCase();
  const selectedYear = yearFilter.value;
  const filteredIssues = newsletters.filter((issue) => {
    const matchesYear =
      selectedYear === "all" || String(issue.year) === selectedYear;
    const searchableText = [
      issue.title,
      issue.year,
      issue.term,
      issue.description,
      issue.file_name,
    ]
      .join(" ")
      .toLocaleLowerCase();

    return matchesYear && searchableText.includes(query);
  });

  issueGrid.replaceChildren(
    ...filteredIssues.map((issue, index) => createIssueCard(issue, index)),
  );
  resultsCount.textContent = `${filteredIssues.length} ${
    filteredIssues.length === 1 ? "issue" : "issues"
  }`;
  emptyState.hidden = filteredIssues.length !== 0;
  emptyState.textContent =
    newsletters.length === 0
      ? "No newsletters have been uploaded yet."
      : "No newsletters match that search. Try another keyword or year.";
}

async function loadNewsletters() {
  resultsCount.textContent = "Loading archive...";
  const response = await fetch("/api/newsletters", {
    headers: { Accept: "application/json" },
  });
  const payload = await response.json();

  if (!response.ok) {
    throw new Error(payload.error || `Archive request failed (${response.status}).`);
  }
  if (!Array.isArray(payload.newsletters)) {
    throw new Error("The local server returned an invalid newsletter list.");
  }

  newsletters = payload.newsletters;
  updateYearOptions();
  renderIssues();
  setArchiveNotice(
    "Newsletter PDFs are stored on this computer. Uploads require the local editor key.",
  );
}

function unlockEditor(event) {
  event.preventDefault();
  const key = String(new FormData(loginForm).get("token") ?? "");
  const button = loginForm.querySelector("button");
  button.disabled = true;
  serviceStatus.textContent = "Checking upload key...";

  fetch("/api/unlock", {
    method: "POST",
    headers: { Authorization: `Bearer ${key}` },
  })
    .then(async (response) => {
      const payload = await response.json();
      if (!response.ok) {
        throw new Error(payload.error || `Unlock request failed (${response.status}).`);
      }

      uploadKey = key;
      loginForm.reset();
      loginForm.hidden = true;
      editorSession.hidden = false;
      uploadForm.hidden = false;
      editorIdentity.textContent = "Upload access unlocked in this browser.";
      serviceStatus.textContent = "Upload access is unlocked until this page is closed.";
    })
    .catch((error) => {
      serviceStatus.textContent = `Could not unlock uploads: ${error.message}`;
    })
    .finally(() => {
      button.disabled = false;
    });
}

function lockEditor() {
  uploadKey = "";
  uploadForm.reset();
  uploadForm.hidden = true;
  editorSession.hidden = true;
  loginForm.hidden = false;
  uploadStatus.textContent = "";
  serviceStatus.textContent = "Enter the local upload key to add a newsletter.";
}

function validateUpload(formData) {
  const year = Number(formData.get("year"));
  const term = String(formData.get("term") ?? "");
  const description = String(formData.get("description") ?? "").trim();
  const file = formData.get("file");

  if (!uploadKey) {
    throw new Error("Unlock editor access before uploading.");
  }
  if (!Number.isInteger(year) || year < 1900 || year > 2100) {
    throw new Error("Enter a valid newsletter year.");
  }
  if (!allowedTerms.includes(term)) {
    throw new Error("Choose a valid term.");
  }
  if (description.length > 500) {
    throw new Error("The description must be 500 characters or fewer.");
  }
  if (!(file instanceof File) || file.size === 0) {
    throw new Error("Choose a PDF newsletter to upload.");
  }
  if (file.size > maxFileSize) {
    throw new Error("The PDF must be 500 MB or smaller.");
  }
  if (!file.name.toLowerCase().endsWith(".pdf")) {
    throw new Error("Only PDF newsletters can be uploaded.");
  }

  return { year, term, description, file };
}

function encodeMetadata(metadata) {
  const bytes = new TextEncoder().encode(JSON.stringify(metadata));
  return btoa(String.fromCharCode(...bytes));
}

async function uploadNewsletter(event) {
  event.preventDefault();
  uploadButton.disabled = true;
  uploadStatus.textContent = "Checking PDF...";

  try {
    const fields = validateUpload(new FormData(uploadForm));
    const fileHeader = await fields.file.slice(0, 5).text();
    if (fileHeader !== "%PDF-") {
      throw new Error("The selected file is not a valid PDF.");
    }

    const response = await fetch("/api/newsletters", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${uploadKey}`,
        "Content-Type": "application/pdf",
        "X-Newsletter-Metadata": encodeMetadata({
          year: fields.year,
          term: fields.term,
          description: fields.description,
          file_name: fields.file.name,
        }),
      },
      body: fields.file,
    });
    const payload = await response.json();

    if (!response.ok) {
      if (response.status === 401) {
        lockEditor();
      }
      throw new Error(payload.error || `Upload failed (${response.status}).`);
    }

    uploadForm.reset();
    uploadForm.elements.namedItem("year").value = String(new Date().getFullYear());
    uploadStatus.textContent = "Newsletter uploaded and added to the archive.";
    await loadNewsletters();
  } catch (error) {
    uploadStatus.textContent = `Upload failed: ${error.message}`;
  } finally {
    uploadButton.disabled = false;
  }
}

async function initialize() {
  if (window.location.protocol === "file:") {
    resultsCount.textContent = "Local server required";
    setArchiveNotice(
      "Start the archive with python3 server.py, then open the local address printed in the terminal.",
      true,
    );
    serviceStatus.textContent = "Use the local server command to enable uploads and downloads.";
    return;
  }

  loginForm.hidden = false;
  serviceStatus.textContent = "Connecting to the local archive...";

  try {
    await loadNewsletters();
    serviceStatus.textContent = "Enter the local upload key to add a newsletter.";
  } catch (error) {
    resultsCount.textContent = "Archive unavailable";
    setArchiveNotice(`Could not load the local archive: ${error.message}`, true);
    serviceStatus.textContent = "Check that the local archive server is running.";
  }
}

searchInput.addEventListener("input", renderIssues);
yearFilter.addEventListener("change", renderIssues);
loginForm.addEventListener("submit", unlockEditor);
signoutButton.addEventListener("click", lockEditor);
uploadForm.addEventListener("submit", uploadNewsletter);
uploadForm.elements.namedItem("year").value = String(new Date().getFullYear());

initialize();
