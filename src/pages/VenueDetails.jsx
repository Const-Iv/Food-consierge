import React from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import './VenueDetails.css';

export default function VenueDetails() {
  const navigate = useNavigate();
  const { id } = useParams();

  const venue = {
    name: 'Joly Woo',
    address: 'Тверская, 12',
    phone: '+7 (495) 123-45-67',
    hours: 'Пн-Вс 10:00-23:00',
    eta_minutes: 8,
    avg_check_rub: 950,
    cuisines: ['Азиатская', 'Китайская'],
  };

  return (
    <div className="page">
      <div className="header">
        <div className="header-content">
          <button
            className="icon-button"
            onClick={() => navigate(-1)}
            aria-label="Назад"
          >
            <span className="icon">←</span>
          </button>
          <div className="logo">Детали места</div>
          <div style={{ width: '40px' }}></div>
        </div>
      </div>

      <main className="main">
        <div className="container">
          <div className="venue-hero">
            <h1>{venue.name}</h1>
            <div className="venue-badges">
              {venue.cuisines.map((cuisine) => (
                <span key={cuisine} className="chip">
                  {cuisine}
                </span>
              ))}
            </div>
          </div>

          <div className="venue-info-card card">
            <div className="info-row">
              <span className="info-icon">📍</span>
              <div className="info-content">
                <span className="info-label">Адрес</span>
                <span className="info-value">{venue.address}</span>
              </div>
            </div>
            <div className="info-row">
              <span className="info-icon">⏱️</span>
              <div className="info-content">
                <span className="info-label">Время до места</span>
                <span className="info-value">{venue.eta_minutes} минут пешком</span>
              </div>
            </div>
            <div className="info-row">
              <span className="info-icon">🕐</span>
              <div className="info-content">
                <span className="info-label">Часы работы</span>
                <span className="info-value">{venue.hours}</span>
              </div>
            </div>
            <div className="info-row">
              <span className="info-icon">💰</span>
              <div className="info-content">
                <span className="info-label">Средний чек</span>
                <span className="info-value">~{venue.avg_check_rub} ₽</span>
              </div>
            </div>
          </div>

          <div className="action-section">
            <h3>Действия</h3>
            <div className="action-buttons-grid">
              <a
                href={`https://2gis.ru/moscow`}
                target="_blank"
                rel="noopener noreferrer"
                className="btn btn-primary btn-full"
              >
                📍 Открыть маршрут
              </a>
              <a
                href={`tel:${venue.phone}`}
                className="btn btn-secondary btn-full"
              >
                📞 Позвонить
              </a>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
