// Set the saved theme before the first stylesheet paints.
function applyTheme(value) {
  const light = value === 'light'
  document.documentElement.dataset.theme = light ? 'light' : 'dark'
  const button = document.getElementById('themeSwitch')
  if (button) {
    button.innerHTML = i(light ? 'moon' : 'sun', 18)
    button.title = 'Switch to ' + (light ? 'dark' : 'light') + ' theme'
    button.setAttribute('aria-label',button.title)
  }
}
function themeControl() {
  const light = document.documentElement.dataset.theme === 'light'
  const label = 'Switch to ' + (light ? 'dark' : 'light') + ' theme'
  return '<button type="button" id="themeSwitch" class="circle" aria-label="'+label+'" title="'+label+'" onclick="toggleTheme()">'+i(light?'moon':'sun',18)+'</button>'
}
function toggleTheme() {
  const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'
  localStorage.setItem('circuitLabTheme',next)
  applyTheme(next)
}
function restoreTheme(){applyTheme(localStorage.getItem('circuitLabTheme'))}
restoreTheme()
window.addEventListener('pageshow',restoreTheme)
window.addEventListener('storage',event=>{if(event.key==='circuitLabTheme')restoreTheme()})
