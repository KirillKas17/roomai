'use client';

import { Crown, Check } from 'lucide-react';

const plans = [
  {
    name: "Pro",
    price: "12",
    period: "/month",
    features: ["Unlimited generations", "HD renders", "AI Inspector", "Commercial use"],
    popular: true
  },
  {
    name: "Studio",
    price: "39",
    period: "/month",
    features: ["Everything in Pro", "Team collaboration", "Exterior redesign", "Priority rendering"],
    popular: false
  }
];

export default function PremiumScreen() {
  return (
    <div className="h-full bg-zinc-950 p-6 overflow-auto">
      <div className="text-center mb-10">
        <Crown className="mx-auto text-yellow-400 mb-4" size={48} />
        <h2 className="text-3xl font-bold">Unlock Premium Power</h2>
        <p className="text-zinc-400 mt-2">Take your designs to the next level</p>
      </div>

      <div className="space-y-6">
        {plans.map((plan) => (
          <div
            key={plan.name}
            className={`bg-zinc-900 rounded-3xl p-6 border ${plan.popular ? 'border-purple-500' : 'border-zinc-800'}`}
          >
            {plan.popular && (
              <div className="inline-block px-4 py-1 bg-purple-500 text-xs font-medium rounded-full mb-4">
                MOST POPULAR
              </div>
            )}
            
            <div className="flex justify-between items-end mb-6">
              <h3 className="text-2xl font-semibold">{plan.name}</h3>
              <div>
                <span className="text-4xl font-bold">${plan.price}</span>
                <span className="text-zinc-500">{plan.period}</span>
              </div>
            </div>

            <ul className="space-y-3 mb-8">
              {plan.features.map((feature, i) => (
                <li key={i} className="flex items-center gap-3">
                  <Check size={18} className="text-emerald-500" />
                  <span>{feature}</span>
                </li>
              ))}
            </ul>

            <button className="w-full py-4 bg-white text-black rounded-2xl font-semibold hover:bg-zinc-200 transition">
              Subscribe to {plan.name}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}