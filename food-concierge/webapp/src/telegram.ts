export interface TelegramUserLike {
  id?: number | string
}

export interface TelegramContactRequestedEvent {
  status?: string
  response?: {
    contact?: {
      phone_number?: string | null
    } | null
  } | null
}

export interface TelegramLocationLike {
  latitude: number
  longitude: number
}

export interface TelegramLocationManagerLike {
  isInited?: boolean
  init: (callback: () => void) => void
  getLocation: (callback: (location: TelegramLocationLike | null) => void) => void
}

export interface TelegramWebAppLike {
  initDataUnsafe?: {
    user?: TelegramUserLike
  }
  LocationManager?: TelegramLocationManagerLike
  requestContact?: () => void
  onEvent?: (
    eventName: 'contactRequested',
    handler: (event: TelegramContactRequestedEvent) => void,
  ) => void
  offEvent?: (
    eventName: 'contactRequested',
    handler: (event: TelegramContactRequestedEvent) => void,
  ) => void
}

type TelegramWindow = Window & {
  Telegram?: {
    WebApp?: TelegramWebAppLike
  }
}

export function getTelegramWebApp(): TelegramWebAppLike | null {
  try {
    return (window as TelegramWindow).Telegram?.WebApp ?? null
  } catch {
    return null
  }
}

export function getTelegramLocationManager(): TelegramLocationManagerLike | null {
  return getTelegramWebApp()?.LocationManager ?? null
}
