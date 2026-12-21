const jobs = [
  { company: 'Vercel', logo: 'V', logoClass: 'company-logo-blue', title: 'Senior Product Engineer', location: 'Remote', type: 'Full-time', match: 94, tags: ['TypeScript', 'React', 'Systems design'] },
  { company: 'Notion', logo: 'N', logoClass: 'company-logo-ink', title: 'Staff Frontend Engineer', location: 'Hybrid', type: 'Full-time', match: 91, tags: ['React', 'Design systems', 'Mentoring'] },
  { company: 'Linear', logo: 'L', logoClass: 'company-logo-orange', title: 'Product Engineer, Growth', location: 'Remote', type: 'Full-time', match: 88, tags: ['React', 'Node.js', 'Experimentation'] },
  { company: 'Atlassian', logo: 'A', logoClass: 'company-logo-blue', title: 'Frontend Engineer', location: 'Hybrid', type: 'Full-time', match: 86, tags: ['JavaScript', 'Accessibility', 'Testing'] },
  { company: 'Figma', logo: 'F', logoClass: 'company-logo-ink', title: 'Software Engineer, Platform', location: 'Remote', type: 'Full-time', match: 84, tags: ['Python', 'APIs', 'Distributed systems'] },
  { company: 'Loom', logo: 'L', logoClass: 'company-logo-orange', title: 'Product Engineer', location: 'Remote', type: 'Full-time', match: 81, tags: ['React', 'Product sense', 'SQL'] },
];

const applications = [
  { company: 'Atlassian', logo: 'A', logoClass: 'company-logo-blue', title: 'Frontend Engineer', match: '96%', status: 'approved', statusLabel: 'Approved', updated: 'Today' },
  { company: 'Vercel', logo: 'V', logoClass: 'company-logo-blue', title: 'Senior Product Engineer', match: '94%', status: 'review', statusLabel: 'Needs review', updated: 'Yesterday' },
  { company: 'Notion', logo: 'N', logoClass: 'company-logo-ink', title: 'Staff Frontend Engineer', match: '91%', status: 'sent', statusLabel: 'Simulated sent', updated: 'Dec 18' },
  { company: 'Linear', logo: 'L', logoClass: 'company-logo-orange', title: 'Product Engineer, Growth', match: '88%', status: 'sent', statusLabel: 'Simulated sent', updated: 'Dec 16' },
];

const pageTitles = { overview: 'Overview', jobs: 'Find roles', applications: 'Applications', profile: 'Profile & resume' };
const viewPanels = [...document.querySelectorAll('[data-view-panel]')];
const navItems = [...document.querySelectorAll('[data-view]')];
const pageTitle = document.querySelector('#page-title');
const toast = document.querySelector('.toast');

function showView(view) {
  viewPanels.forEach((panel) => panel.classList.toggle('is-visible', panel.dataset.viewPanel === view));
  navItems.forEach((item) => {
    const active = item.dataset.view === view;
    item.classList.toggle('is-active', active);
    if (active) item.setAttribute('aria-current', 'page'); else item.removeAttribute('aria-current');
  });
  pageTitle.textContent = pageTitles[view] || 'Overview';
  document.querySelector('.sidebar')?.classList.remove('is-open');
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function renderJobs(filterText = '', location = 'all') {
  const normalized = filterText.trim().toLowerCase();
  const filtered = jobs.filter((job) => {
    const searchable = `${job.company} ${job.title} ${job.tags.join(' ')}`.toLowerCase();
    return (!normalized || searchable.includes(normalized)) && (location === 'all' || job.location.toLowerCase() === location);
  });
  document.querySelector('#result-count').textContent = `${filtered.length} role${filtered.length === 1 ? '' : 's'}`;
  document.querySelector('#jobs-grid').innerHTML = filtered.length ? filtered.map((job) => `
    <article class="job-card panel">
      <div class="company-line"><div class="company-logo ${job.logoClass}">${job.logo}</div><span>${job.match}% match</span></div>
      <h3>${job.title}</h3><p>${job.company} · ${job.location} · ${job.type}</p>
      <div class="tag-list">${job.tags.map((tag) => `<span>${tag}</span>`).join('')}</div>
      <div class="job-card-footer"><span class="match-badge">Strong fit</span><button class="text-button" type="button" data-action="review" data-role="${job.title}">Review role →</button></div>
    </article>`).join('') : '<div class="panel" style="grid-column:1/-1;padding:28px;color:var(--muted)">No roles match those filters. Try a broader search.</div>';
}

function renderApplications(status = 'all') {
  const filtered = applications.filter((application) => status === 'all' || application.status === status);
  document.querySelector('#application-rows').innerHTML = filtered.map((application) => `
    <div class="application-row">
      <div class="application-role"><span class="company-logo ${application.logoClass}">${application.logo}</span><span><strong>${application.title}</strong><small>${application.company}</small></span></div>
      <span class="muted">${application.company}</span><strong>${application.match}</strong>
      <span class="status-pill status-${application.status}">${application.statusLabel}</span><span class="muted">${application.updated}</span>
      <button class="row-action" type="button" aria-label="Open ${application.title}">···</button>
    </div>`).join('');
}

function announce(message) {
  toast.textContent = message; toast.classList.add('is-visible');
  window.clearTimeout(announce.timeout); announce.timeout = window.setTimeout(() => toast.classList.remove('is-visible'), 2500);
}

navItems.forEach((item) => item.addEventListener('click', () => showView(item.dataset.view)));
document.querySelectorAll('[data-go]').forEach((button) => button.addEventListener('click', () => showView(button.dataset.go)));
document.querySelector('#search-button').addEventListener('click', () => renderJobs(document.querySelector('#job-search').value, document.querySelector('#location-filter').value));
document.querySelector('#job-search').addEventListener('keydown', (event) => { if (event.key === 'Enter') document.querySelector('#search-button').click(); });
document.querySelector('#location-filter').addEventListener('change', (event) => renderJobs(document.querySelector('#job-search').value, event.target.value));
document.querySelectorAll('.tab').forEach((tab) => tab.addEventListener('click', () => { document.querySelectorAll('.tab').forEach((item) => { item.classList.remove('is-active'); item.setAttribute('aria-selected', 'false'); }); tab.classList.add('is-active'); tab.setAttribute('aria-selected', 'true'); renderApplications(tab.dataset.status); }));
document.addEventListener('click', (event) => { const target = event.target.closest('[data-action="review"]'); if (target) announce(`Review flow ready for ${target.dataset.role}.`); if (event.target.closest('.bookmark')) { const bookmark = event.target.closest('.bookmark'); bookmark.classList.toggle('is-saved'); bookmark.textContent = bookmark.classList.contains('is-saved') ? '♥' : '♡'; announce(bookmark.classList.contains('is-saved') ? 'Role saved to your shortlist.' : 'Role removed from your shortlist.'); } });
document.querySelector('.mobile-menu').addEventListener('click', (event) => { const sidebar = document.querySelector('.sidebar'); const open = sidebar.classList.toggle('is-open'); event.currentTarget.setAttribute('aria-expanded', String(open)); });
renderJobs(); renderApplications();
