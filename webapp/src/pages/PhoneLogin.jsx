import { useState, useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'

function formatPhone(digits) {
  if (!digits) return ''
  const d = digits.slice(0, 10)
  let result = ''
  if (d.length > 0) result += `(${d.slice(0, 3)}`
  if (d.length >= 3) result += `) `
  if (d.length > 3) result += d.slice(3, 6)
  if (d.length > 6) result += `-${d.slice(6, 8)}`
  if (d.length > 8) result += `-${d.slice(8, 10)}`
  return result
}

export default function PhoneLogin() {
  const navigate = useNavigate()
  const [phone, setPhone] = useState('')
  const [step, setStep] = useState('phone') // 'phone' | 'otp'
  const [otp, setOtp] = useState(['', '', '', ''])
  const [timer, setTimer] = useState(59)
  const otpRefs = useRef([])

  // Countdown timer for OTP resend
  useEffect(() => {
    if (step !== 'otp') return
    if (timer <= 0) return
    const id = setInterval(() => setTimer((t) => t - 1), 1000)
    return () => clearInterval(id)
  }, [step, timer])

  const handlePhoneChange = (e) => {
    const raw = e.target.value.replace(/\D/g, '').slice(0, 10)
    setPhone(raw)
  }

  const handleSendCode = () => {
    if (phone.length < 10) return
    setStep('otp')
    setTimer(59)
    setOtp(['', '', '', ''])
    setTimeout(() => otpRefs.current[0]?.focus(), 50)
  }

  const handleOtpChange = (index, value) => {
    const digit = value.replace(/\D/g, '').slice(-1)
    const next = [...otp]
    next[index] = digit
    setOtp(next)
    if (digit && index < 3) {
      otpRefs.current[index + 1]?.focus()
    }
  }

  const handleOtpKeyDown = (index, e) => {
    if (e.key === 'Backspace' && !otp[index] && index > 0) {
      otpRefs.current[index - 1]?.focus()
    }
  }

  const handleResend = () => {
    if (timer > 0) return
    setTimer(59)
    setOtp(['', '', '', ''])
    otpRefs.current[0]?.focus()
  }

  const handleContinue = () => {
    const code = otp.join('')
    if (code.length < 4) return
    localStorage.setItem('fc_phone', `+7${phone}`)
    navigate('/onboarding/consents')
  }

  const isCodeComplete = otp.every((d) => d !== '')

  return (
    <div className="min-h-screen bg-surface flex flex-col">
      {/* Header */}
      <header className="flex justify-between items-center w-full px-6 py-4">
        <button
          onClick={() => navigate(-1)}
          className="p-2 hover:bg-surface-container rounded-full transition-colors active:scale-95"
        >
          <span className="material-symbols-outlined text-on-surface-variant">arrow_back</span>
        </button>
        <h1 className="font-headline font-bold text-xl text-primary">Тур-де-Кафе</h1>
        <div className="w-10" />
      </header>

      <main className="flex-1 px-6 pt-8 max-w-md mx-auto w-full">
        {/* Logo placeholder */}
        <div className="flex justify-center mb-6">
          <div className="w-16 h-16 rounded-full bg-primary-container flex items-center justify-center">
            <span className="material-symbols-outlined text-on-primary-container text-3xl">local_cafe</span>
          </div>
        </div>

        <h2 className="font-headline text-2xl font-bold text-on-background mb-2 text-center">
          Войти по номеру телефона
        </h2>
        <p className="text-on-surface-variant text-sm text-center mb-8">
          Сохраним ваши настройки и будем подбирать точнее на следующих запросах
        </p>

        {/* Phone input */}
        <div className="mb-6">
          <label className="text-on-surface-variant text-sm font-medium mb-2 block">
            Номер телефона
          </label>
          <div className="flex items-center gap-2 bg-surface-container rounded-[1rem] px-4 py-3 border border-outline-variant focus-within:border-primary transition-colors">
            <span className="text-on-surface font-medium text-base shrink-0">+7</span>
            <input
              type="tel"
              inputMode="numeric"
              value={formatPhone(phone)}
              onChange={handlePhoneChange}
              placeholder="(900) 000-00-00"
              className="flex-1 bg-transparent outline-none text-on-surface text-base font-body placeholder:text-outline"
              disabled={step === 'otp'}
            />
          </div>
        </div>

        {step === 'phone' && (
          <button
            onClick={handleSendCode}
            disabled={phone.length < 10}
            className="w-full py-3.5 rounded-full bg-gradient-to-r from-primary to-primary-container text-on-primary font-semibold text-base transition-all active:scale-95 disabled:opacity-40 disabled:active:scale-100"
          >
            Отправить код
          </button>
        )}

        {step === 'otp' && (
          <div className="space-y-6">
            {/* OTP boxes */}
            <div>
              <label className="text-on-surface-variant text-sm font-medium mb-3 block">
                Код из SMS
              </label>
              <div className="flex gap-3 justify-center">
                {otp.map((digit, i) => (
                  <input
                    key={i}
                    ref={(el) => (otpRefs.current[i] = el)}
                    type="text"
                    inputMode="numeric"
                    maxLength={1}
                    value={digit}
                    onChange={(e) => handleOtpChange(i, e.target.value)}
                    onKeyDown={(e) => handleOtpKeyDown(i, e)}
                    className="w-14 h-14 text-center text-2xl font-bold text-on-surface bg-surface-container rounded-[1rem] border border-outline-variant focus:border-primary focus:ring-2 focus:ring-primary/20 outline-none transition-all"
                  />
                ))}
              </div>
            </div>

            {/* Resend timer */}
            <div className="text-center">
              {timer > 0 ? (
                <p className="text-on-surface-variant text-sm">
                  Отправить код повторно через{' '}
                  <span className="font-semibold text-on-surface">{timer}с</span>
                </p>
              ) : (
                <button
                  onClick={handleResend}
                  className="text-primary font-semibold text-sm hover:underline active:scale-95"
                >
                  Отправить код повторно
                </button>
              )}
            </div>

            {/* Continue */}
            <button
              onClick={handleContinue}
              disabled={!isCodeComplete}
              className="w-full py-3.5 rounded-full bg-gradient-to-r from-primary to-primary-container text-on-primary font-semibold text-base transition-all active:scale-95 disabled:opacity-40 disabled:active:scale-100 flex items-center justify-center gap-2"
            >
              Продолжить
              <span className="material-symbols-outlined text-xl">arrow_forward</span>
            </button>
          </div>
        )}
      </main>

      {/* Footer */}
      <div className="px-6 py-6 text-center">
        <p className="text-on-surface-variant text-xs leading-relaxed uppercase tracking-widest">
          Ваша приватность — наш приоритет
        </p>
      </div>
    </div>
  )
}
