/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        institucional: '#213B35',
        terracota: { DEFAULT: '#9E392A', hover: '#832E23' },
        papel: '#F6F0E5',
        superficie: '#FFFCF6',
        secundario: '#535C51',
        borda: '#7E8376',
        filete: '#D6CDBD',
        urgencia: { DEFAULT: '#782A26', fundo: '#F8E5E0' },
        integridade: { DEFAULT: '#285444', fundo: '#E5EFE6' },
        alerta: { DEFAULT: '#624414', fundo: '#F7EACF' },
        navy: { 900: '#213B35', 800: '#285444', 700: '#405F54' },
      },
      fontFamily: {
        sans: ['"Atkinson Hyperlegible Next"', '"Segoe UI"', 'system-ui', 'sans-serif'],
        editorial: ['Literata', 'Georgia', 'serif'],
        protocolo: ['"Cascadia Mono"', 'Consolas', '"Courier New"', 'monospace'],
      },
      fontSize: {
        abertura: ['clamp(2.5rem, 5.5vw, 4.25rem)', { lineHeight: '1.04', letterSpacing: '-0.035em' }],
        secao: ['clamp(1.75rem, 3.5vw, 2.5rem)', { lineHeight: '1.15', letterSpacing: '-0.02em' }],
        leitura: ['1.125rem', { lineHeight: '1.55' }],
      },
      maxWidth: { pagina: '70rem', leitura: '60ch' },
      spacing: { toque: '3rem' },
      borderRadius: { controle: '0.25rem' },
    },
  },
  plugins: [],
};
