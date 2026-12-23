/* global window, document, navigator, IntersectionObserver */
const directory = document.querySelector("#directory");
const links = [...directory.querySelectorAll("nav a")];
const sections = links.map(link => document.querySelector(link.hash));
const search = document.querySelector("#search");
const menu = document.querySelector("#menu");
const viewer = document.querySelector("dialog");
const preview = viewer.querySelector("img");

function showMenu(open) {
  directory.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
  if (open) search.focus();
}

menu.addEventListener("click", () => showMenu(!directory.classList.contains("open")));
document.addEventListener("click", event => {
  if (!menu.contains(event.target) && (!directory.contains(event.target) || event.target.closest("a"))) {
    showMenu(false);
  }
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && directory.classList.contains("open")) {
    showMenu(false);
    menu.focus();
  }
});

const content = sections.map((section, i) => (links[i].textContent + section.textContent).toLowerCase());
search.addEventListener("input", () => {
  const query = search.value.trim().toLowerCase();
  links.forEach((link, i) => { link.hidden = !content[i].includes(query); });
  directory.querySelectorAll("nav b").forEach(title => { title.hidden = !!query; });
  document.querySelector("#empty").hidden = links.some(link => !link.hidden);
  directory.scrollTop = 0;
});

const observer = new IntersectionObserver(() => {
  const current = sections.findIndex(section => section.getBoundingClientRect().bottom > 120);
  links.forEach((link, i) => {
    if (i === current) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  });
  const active = links[current];
  if (!active || search.value || directory.matches(":hover, :focus-within") || !directory.offsetHeight) return;
  if (active.offsetTop < directory.scrollTop + 60 ||
      active.offsetTop > directory.scrollTop + directory.clientHeight - 45) {
    directory.scrollTop = active.offsetTop - directory.clientHeight / 2;
  }
}, { rootMargin: "-120px 0px 0px" });
sections.forEach(section => observer.observe(section));

document.querySelectorAll(".zoom").forEach(link => {
  link.addEventListener("click", event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    preview.src = link.querySelector("img").src;
    preview.alt = link.querySelector("img").alt;
    preview.classList.remove("full");
    viewer.showModal();
    viewer.scrollTo(0, 0);
  });
});
preview.addEventListener("click", () => preview.classList.toggle("full"));
viewer.addEventListener("click", event => {
  if (event.target !== preview) viewer.close();
});

document.querySelectorAll(".sampleTitle").forEach(title => {
  if (title.textContent.startsWith("删除")) return;
  const code = title.nextElementSibling.querySelector("code");
  const copy = document.createElement("button");
  copy.textContent = "复制";
  copy.setAttribute("aria-live", "polite");
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(code.textContent);
      copy.textContent = "已复制";
    } catch {
      window.getSelection().selectAllChildren(code);
      copy.textContent = "请手动复制选中内容";
    }
    window.setTimeout(() => { copy.textContent = "复制"; }, 2200);
  });
  title.append(copy);
});

document.querySelectorAll(".checks li").forEach(item => {
  const input = document.createElement("input");
  input.type = "checkbox";
  const label = document.createElement("label");
  label.append(input, item.textContent);
  item.replaceChildren(label);
});

document.querySelector("#print").addEventListener("click", async () => {
  const images = [...document.querySelectorAll("figure img")];
  images.forEach(img => { img.loading = "eager"; });
  await Promise.allSettled(images.map(img => img.decode()));
  window.print();
});
