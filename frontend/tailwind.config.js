/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        'arise-bg': '#020710',
        'arise-deep': '#040C1A',
        'arise-panel': '#071528',
        'arise-cyan': '#00E5FF',
        'arise-cyan-soft': '#67E8F9',
        'arise-blue': '#0EA5E9',
        'arise-gold': '#F59E0B',
        'arise-amber': '#FBBF24',
      },
      fontFamily: {
        display: ['Orbitron', 'system-ui', 'sans-serif'],
        hud: ['Rajdhani', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        'cyan-glow': '0 0 24px rgba(0, 229, 255, 0.28), inset 0 0 18px rgba(0, 229, 255, 0.08)',
        'gold-glow': '0 0 22px rgba(245, 158, 11, 0.35), inset 0 0 14px rgba(245, 158, 11, 0.1)',
      },
    },
  },
  plugins: [],
};
