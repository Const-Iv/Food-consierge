import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { supabase } from '../lib/supabase';
import './Onboarding.css';

const steps = [
  {
    id: 'location',
    title: 'Где вы обычно едите?',
    subtitle: 'Поможет подбирать места рядом',
  },
  {
    id: 'restrictions',
    title: 'Есть ограничения по еде?',
    subtitle: 'Выберите, если есть',
  },
  {
    id: 'preferences',
    title: 'Что вам обычно нравится?',
    subtitle: 'Выберите до 3 вариантов',
  },
  {
    id: 'budget',
    title: 'Какой чек обычно ок?',
    subtitle: 'Средний бюджет на прием пищи',
  },
  {
    id: 'priorities',
    title: 'Что важнее чаще всего?',
    subtitle: 'Выберите до 2 вариантов',
  },
];

const restrictions = [
  { id: 'dairy_free', label: 'Без молочки' },
  { id: 'gluten_free', label: 'Без глютена' },
  { id: 'vegetarian', label: 'Вегетарианское' },
  { id: 'vegan', label: 'Веганское' },
];

const cuisines = [
  'Азиатская кухня',
  'Европейская',
  'Итальянская',
  'Кафе / кофейни',
  'ЗОЖ / боулы',
  'Рыба / морепродукты',
  'Мясо / гриль',
  'Пекарни',
];

const budgetOptions = [
  { value: 500, label: 'до 500 ₽' },
  { value: 1000, label: '500-1000 ₽' },
  { value: 1500, label: '1000-1500 ₽' },
  { value: 2000, label: '1500+ ₽' },
];

const priorities = [
  { id: 'speed', label: 'Быстро', bias: 'speed_bias_level' },
  { id: 'healthy', label: 'Полезно', bias: 'healthy_bias_level' },
  { id: 'protein', label: 'Побольше белка', bias: 'protein_bias_level' },
];

export default function Onboarding({ user, onComplete }) {
  const navigate = useNavigate();
  const [currentStep, setCurrentStep] = useState(0);
  const [loading, setLoading] = useState(false);

  const [city, setCity] = useState('moscow');
  const [selectedRestrictions, setSelectedRestrictions] = useState({});
  const [selectedCuisines, setSelectedCuisines] = useState([]);
  const [budget, setBudget] = useState(1000);
  const [selectedPriorities, setSelectedPriorities] = useState([]);

  const handleNext = async () => {
    if (currentStep < steps.length - 1) {
      setCurrentStep(currentStep + 1);
    } else {
      await handleComplete();
    }
  };

  const handleComplete = async () => {
    setLoading(true);

    try {
      await supabase.from('user_restriction_profiles').insert([
        {
          user_id: user.id,
          ...selectedRestrictions,
        },
      ]);

      const preferences = {
        user_id: user.id,
        budget_max_rub: budget,
        preferred_cuisines: selectedCuisines,
      };

      selectedPriorities.forEach((p) => {
        const priority = priorities.find((pr) => pr.id === p);
        if (priority) {
          preferences[priority.bias] = 0.8;
        }
      });

      await supabase.from('user_preference_profiles').insert([preferences]);

      await supabase
        .from('users')
        .update({ city_id: city, onboarding_completed: true })
        .eq('id', user.id);

      onComplete();
      navigate('/');
    } catch (error) {
      console.error('Error completing onboarding:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleBack = () => {
    if (currentStep > 0) {
      setCurrentStep(currentStep - 1);
    }
  };

  const toggleRestriction = (id) => {
    setSelectedRestrictions((prev) => ({
      ...prev,
      [id]: !prev[id],
    }));
  };

  const toggleCuisine = (cuisine) => {
    setSelectedCuisines((prev) => {
      if (prev.includes(cuisine)) {
        return prev.filter((c) => c !== cuisine);
      }
      if (prev.length < 3) {
        return [...prev, cuisine];
      }
      return prev;
    });
  };

  const togglePriority = (priority) => {
    setSelectedPriorities((prev) => {
      if (prev.includes(priority)) {
        return prev.filter((p) => p !== priority);
      }
      if (prev.length < 2) {
        return [...prev, priority];
      }
      return prev;
    });
  };

  const canProceed = () => {
    switch (steps[currentStep].id) {
      case 'location':
        return city;
      case 'preferences':
        return selectedCuisines.length > 0;
      default:
        return true;
    }
  };

  const renderStep = () => {
    switch (steps[currentStep].id) {
      case 'location':
        return (
          <div className="step-content">
            <div className="city-selector">
              <button
                className={`city-option ${city === 'moscow' ? 'active' : ''}`}
                onClick={() => setCity('moscow')}
              >
                Москва
              </button>
            </div>
          </div>
        );

      case 'restrictions':
        return (
          <div className="step-content">
            <div className="options-grid">
              {restrictions.map((restriction) => (
                <button
                  key={restriction.id}
                  className={`chip ${selectedRestrictions[restriction.id] ? 'active' : ''}`}
                  onClick={() => toggleRestriction(restriction.id)}
                >
                  {restriction.label}
                </button>
              ))}
            </div>
            <p className="hint">Можно пропустить, если нет ограничений</p>
          </div>
        );

      case 'preferences':
        return (
          <div className="step-content">
            <div className="options-grid">
              {cuisines.map((cuisine) => (
                <button
                  key={cuisine}
                  className={`chip ${selectedCuisines.includes(cuisine) ? 'active' : ''}`}
                  onClick={() => toggleCuisine(cuisine)}
                  disabled={!selectedCuisines.includes(cuisine) && selectedCuisines.length >= 3}
                >
                  {cuisine}
                </button>
              ))}
            </div>
            <p className="hint">{selectedCuisines.length}/3 выбрано</p>
          </div>
        );

      case 'budget':
        return (
          <div className="step-content">
            <div className="budget-options">
              {budgetOptions.map((option) => (
                <button
                  key={option.value}
                  className={`budget-option ${budget === option.value ? 'active' : ''}`}
                  onClick={() => setBudget(option.value)}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </div>
        );

      case 'priorities':
        return (
          <div className="step-content">
            <div className="options-grid">
              {priorities.map((priority) => (
                <button
                  key={priority.id}
                  className={`chip ${selectedPriorities.includes(priority.id) ? 'active' : ''}`}
                  onClick={() => togglePriority(priority.id)}
                  disabled={!selectedPriorities.includes(priority.id) && selectedPriorities.length >= 2}
                >
                  {priority.label}
                </button>
              ))}
            </div>
            <p className="hint">{selectedPriorities.length}/2 выбрано</p>
          </div>
        );

      default:
        return null;
    }
  };

  return (
    <div className="onboarding-page">
      <div className="onboarding-header">
        <div className="progress-bar">
          <div
            className="progress-fill"
            style={{ width: `${((currentStep + 1) / steps.length) * 100}%` }}
          />
        </div>
        <p className="step-counter">
          Шаг {currentStep + 1} из {steps.length}
        </p>
      </div>

      <div className="onboarding-content">
        <div className="step-header">
          <h2>{steps[currentStep].title}</h2>
          <p>{steps[currentStep].subtitle}</p>
        </div>

        {renderStep()}
      </div>

      <div className="onboarding-footer">
        {currentStep > 0 && (
          <button className="btn btn-secondary" onClick={handleBack}>
            Назад
          </button>
        )}
        <button
          className="btn btn-primary btn-full"
          onClick={handleNext}
          disabled={!canProceed() || loading}
        >
          {loading ? 'Сохранение...' : currentStep === steps.length - 1 ? 'Завершить' : 'Далее'}
        </button>
      </div>
    </div>
  );
}
