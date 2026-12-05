/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#f1f8f3',
          100: '#dceee1',
          200: '#b9ddc5',
          300: '#8bc3a0',
          400: '#58a377',
          500: '#38865a',
          600: '#2d6a4f',
          700: '#25543f',
          800: '#1f4634',
          900: '#1a3d2b',
          950: '#0f261a',
        },
        sand: {
          50: '#fbf9f4',
          100: '#f5f1e6',
          200: '#eae2cd',
          300: '#dbceac',
        },
        clay: {
          400: '#c97b4a',
          500: '#b4653a',
          600: '#95502e',
        },
      },
      fontFamily: {
        sans: ['Segoe UI', 'Inter', 'system-ui', '-apple-system', 'sans-serif'],
      },
      boxShadow: {
        card: '0 1px 2px rgba(16, 40, 27, 0.06), 0 8px 24px -12px rgba(16, 40, 27, 0.18)',
      },
      keyframes: {
        'fade-in': {
          '0%': { opacity: '0', transform: 'translateY(6px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
      },
      animation: {
        'fade-in': 'fade-in 0.25s ease-out',
      },
    },
  },
  plugins: [],
}
