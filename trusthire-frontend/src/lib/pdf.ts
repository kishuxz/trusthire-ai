export async function openBackendPDF(path: string): Promise<void> {
  const token = localStorage.getItem('th_token')
  const base = 'http://127.0.0.1:8000'
  
  console.log('Opening PDF:', base + path)
  
  try {
    const res = await fetch(`${base}${path}`, {
      headers: token ? { 'Authorization': `Bearer ${token}` } : {}
    })
    console.log('PDF response status:', res.status)
    if (!res.ok) {
      alert(`Could not load report (${res.status}). Please try again.`)
      return
    }
    
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    window.open(url, '_blank')
  } catch (e) {
    console.error('PDF fetch error:', e)
    alert('Could not load report. Make sure backend is running at localhost:8000')
  }
}
