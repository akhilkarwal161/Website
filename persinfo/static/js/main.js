function initThemeToggle() {
    const toggleCheckbox = document.getElementById('theme-toggle');
    if (!toggleCheckbox) return;

    const currentTheme = document.documentElement.getAttribute('data-theme') || 'light';
    toggleCheckbox.checked = (currentTheme === 'dark');

    toggleCheckbox.addEventListener('change', () => {
        const target = toggleCheckbox.checked ? 'dark' : 'light';
        document.documentElement.setAttribute('data-theme', target);
        try {
            localStorage.setItem('theme', target);
        } catch (e) {}
    });
}

function initProjectFilters() {
    const filterBar = document.getElementById('tech-filter-bar');
    const grid = document.getElementById('projects-grid');
    if (!filterBar || !grid) return;

    const buttons = Array.from(filterBar.querySelectorAll('.filter-chip'));
    const cards = Array.from(grid.querySelectorAll('.project-card'));
    const statusEl = document.getElementById('projects-filter-status');
    const emptyEl = document.getElementById('projects-empty-filter');
    const resetBtn = document.getElementById('reset-project-filter');

    function applyFilter(selectedTech) {
        let visibleCount = 0;

        cards.forEach((card) => {
            const techList = card.getAttribute('data-technologies') || '';
            const matches = selectedTech === 'all' || techList.includes(`|${selectedTech}|`);
            card.hidden = !matches;
            if (matches) visibleCount += 1;
        });

        buttons.forEach((btn) => {
            const isActive = btn.getAttribute('data-tech') === selectedTech;
            btn.classList.toggle('is-active', isActive);
            btn.setAttribute('aria-pressed', isActive ? 'true' : 'false');
        });

        if (statusEl) {
            const noun = visibleCount === 1 ? 'project' : 'projects';
            statusEl.textContent = selectedTech === 'all'
                ? `Showing ${visibleCount} ${noun}`
                : `Showing ${visibleCount} ${noun} matching "${selectedTech}"`;
        }

        if (emptyEl) {
            emptyEl.hidden = visibleCount > 0;
        }
    }

    filterBar.addEventListener('click', (event) => {
        const button = event.target.closest('.filter-chip');
        if (!button) return;
        const selectedTech = button.getAttribute('data-tech') || 'all';
        applyFilter(selectedTech);
    });

    if (resetBtn) {
        resetBtn.addEventListener('click', () => applyFilter('all'));
    }
}

document.addEventListener('DOMContentLoaded', () => {
    initThemeToggle();
    initProjectFilters();
});
