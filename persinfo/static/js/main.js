document.addEventListener('DOMContentLoaded', () => {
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
});
