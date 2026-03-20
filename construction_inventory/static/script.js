// ── Modal ────────────────────────────────────────────────
function openModal(id) {
    const m = document.getElementById(id);
    if (m) { m.classList.add('active'); document.body.style.overflow = 'hidden'; }
}
function closeModal(id) {
    const m = document.getElementById(id);
    if (m) { m.classList.remove('active'); document.body.style.overflow = ''; }
}
window.addEventListener('click', e => {
    if (e.target.classList.contains('modal')) {
        e.target.classList.remove('active');
        document.body.style.overflow = '';
    }
});
window.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
        document.querySelectorAll('.modal.active').forEach(m => {
            m.classList.remove('active');
            document.body.style.overflow = '';
        });
    }
});

// ── Active sidebar link ──────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
    const path = window.location.pathname;
    document.querySelectorAll('.sidebar-menu a').forEach(link => {
        const href = link.getAttribute('href');
        if (href && (path === href || (href !== '/' && path.startsWith(href)))) {
            link.classList.add('active');
        }
    });

    // Auto-dismiss alerts after 4.5s
    document.querySelectorAll('.alert').forEach(alert => {
        setTimeout(() => {
            alert.style.transition = 'opacity 0.5s, transform 0.5s';
            alert.style.opacity = '0';
            alert.style.transform = 'translateX(20px)';
            setTimeout(() => alert.remove(), 500);
        }, 4500);
    });

    // Scroll buttons
    addScrollButtons();

    // Animate stat cards on load
    document.querySelectorAll('.stat-card').forEach((card, i) => {
        card.style.opacity = '0';
        card.style.transform = 'translateY(16px)';
        setTimeout(() => {
            card.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
            card.style.opacity = '1';
            card.style.transform = 'translateY(0)';
        }, i * 80);
    });

    // Animate content boxes
    document.querySelectorAll('.content-box').forEach((box, i) => {
        box.style.opacity = '0';
        box.style.transform = 'translateY(12px)';
        setTimeout(() => {
            box.style.transition = 'opacity 0.35s ease, transform 0.35s ease';
            box.style.opacity = '1';
            box.style.transform = 'translateY(0)';
        }, 150 + i * 60);
    });
});

function confirmDelete(name) {
    return confirm(`Are you sure you want to delete "${name}"? This action cannot be undone.`);
}

// ── Scroll buttons ───────────────────────────────────────
function addScrollButtons() {
    if (!document.querySelector('.main-content')) return;

    const scrollTop = document.createElement('button');
    scrollTop.className = 'scroll-btn scroll-top';
    scrollTop.innerHTML = '<i class="fas fa-chevron-up"></i>';
    scrollTop.title = 'Back to top';
    scrollTop.onclick = () => window.scrollTo({ top: 0, behavior: 'smooth' });

    const scrollBottom = document.createElement('button');
    scrollBottom.className = 'scroll-btn scroll-bottom';
    scrollBottom.innerHTML = '<i class="fas fa-chevron-down"></i>';
    scrollBottom.title = 'Go to bottom';
    scrollBottom.onclick = () => window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' });

    document.body.appendChild(scrollTop);
    document.body.appendChild(scrollBottom);

    window.addEventListener('scroll', () => {
        const scrolled = window.scrollY;
        const maxScroll = document.body.scrollHeight - window.innerHeight;
        scrollTop.classList.toggle('show', scrolled > 300);
        scrollBottom.classList.toggle('show', scrolled < maxScroll - 300);
    }, { passive: true });
}

// ── Search table ─────────────────────────────────────────
function searchTable(tableId) {
    const searchBox = document.querySelector('.search-box input');
    if (!searchBox) return;
    const filter = searchBox.value.toUpperCase();
    const table  = document.getElementById(tableId);
    if (!table) return;
    table.querySelectorAll('tbody tr').forEach(row => {
        row.style.display = row.textContent.toUpperCase().includes(filter) ? '' : 'none';
    });
}
