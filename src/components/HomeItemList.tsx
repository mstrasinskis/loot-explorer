import React from 'react'
import { useNavigate } from 'react-router-dom'
import { useLiveQuery } from 'dexie-react-hooks'
import { db } from '../db'
import { ITEM_SIZES, type ItemSize } from '../itemSize'
import { useHomeFiltersStore } from '../store'
import HomeFiltersBox from './HomeFiltersBox'
import { calculateRealMonthlyCost } from '../utils/itemCostUtils'

const normalizeFilterValue = (value: string): string => value.trim().toLowerCase()

const isItemSize = (value: string): value is ItemSize => {
  return (ITEM_SIZES as readonly string[]).includes(value)
}

const HomeItemList: React.FC = () => {
  const navigate = useNavigate()
  const items = useLiveQuery(() => db.items.toArray())
  const { deselectedTags, deselectedMaterials, deselectedColors, deselectedSizes } = useHomeFiltersStore()

  const deleteItem = async (id: string) => {
    await db.items.delete(id)
  }

  const filteredItems = React.useMemo(() => {
    const sourceItems = items ?? []

    return sourceItems.filter((item) => {
      const normalizedTags = item.tags.map(normalizeFilterValue).filter((tag) => tag !== '')
      const normalizedMaterial = normalizeFilterValue(item.material || '')
      const normalizedColor = normalizeFilterValue(item.color || '')
      const normalizedSize = (item.size || '').toUpperCase()

      const matchesTag = normalizedTags.some((tag) => !deselectedTags.includes(tag))
      const matchesMaterial = normalizedMaterial !== '' && !deselectedMaterials.includes(normalizedMaterial)
      const matchesColor = normalizedColor !== '' && !deselectedColors.includes(normalizedColor)
      const matchesSize = isItemSize(normalizedSize) && !deselectedSizes.includes(normalizedSize)

      return matchesTag && matchesMaterial && matchesColor && matchesSize
    })
  }, [items, deselectedTags, deselectedMaterials, deselectedColors, deselectedSizes])

  const sourceItems = items ?? []
  const totalItemsCount = sourceItems.length
  const visibleItemsCount = filteredItems.length

  return (
    <section className="space-y-6">
      <HomeFiltersBox items={sourceItems} />

      <div className="flex justify-between items-center">
        <h2 className="text-2xl font-bold text-slate-800">Your Belongings</h2>
        <span data-test-id="filters-summary" className="text-xs font-medium text-slate-400">
          {visibleItemsCount}/{totalItemsCount}
        </span>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4">
        {filteredItems.map(item => {
          const realMonthlyCost = calculateRealMonthlyCost(item.purchasePrice || 0, item.purchaseDate)

          return (
            <div
              key={item.id}
              onClick={() => navigate(`/item/${item.id}`)}
              data-test-id={`item-card-${item.id}`}
              className="group bg-white rounded-2xl shadow-sm border border-slate-100 overflow-hidden hover:shadow-md transition-all duration-300 cursor-pointer active:scale-95"
            >
            <div className="aspect-square bg-slate-100 relative overflow-hidden">
              {item.photo ? (
                <img
                  src={item.photo}
                  alt={item.name}
                  className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
                />
              ) : (
                <div className="w-full h-full flex items-center justify-center text-slate-300">
                  <span className="text-4xl">📦</span>
                </div>
              )}
              <button
                onClick={(e) => {
                  e.stopPropagation()
                  if (confirm('Delete this item?')) void deleteItem(item.id)
                }}
                className="absolute top-2 right-2 p-2 bg-white/90 hover:bg-red-500 hover:text-white rounded-full shadow-sm opacity-0 group-hover:opacity-100 transition-all duration-200"
              >
                <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
            <div className="p-3 space-y-2">
              <h3 data-test-id={`item-name-${item.id}`} className="font-bold text-slate-800 truncate text-sm">{item.name}</h3>
              {item.description && (
                <p data-test-id={`item-description-${item.id}`} className="text-[11px] text-slate-500 line-clamp-2 leading-snug">
                  {item.description}
                </p>
              )}

              <div className="flex flex-wrap gap-1">
                {item.tags.map(tag => (
                  <span key={tag} className="text-[9px] bg-slate-100 text-slate-500 px-1.5 py-0.5 rounded-md uppercase font-bold tracking-wider">
                    {tag}
                  </span>
                ))}
              </div>

              <div className="grid grid-cols-2 gap-y-1 gap-x-2 text-[10px] border-t border-slate-50 pt-2">
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Size</span>
                  <span data-test-id={`item-size-${item.id}`} className="text-slate-700 font-semibold truncate">{item.size || 'N/A'}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Color</span>
                  <span data-test-id={`item-color-${item.id}`} className="text-slate-700 font-semibold truncate capitalize">{item.color || 'N/A'}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Material</span>
                  <span className="text-slate-700 font-semibold truncate capitalize">{item.material || 'N/A'}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Weight</span>
                  <span data-test-id={`item-weight-${item.id}`} className="text-slate-700 font-semibold">{item.weight ? `${item.weight} kg` : 'N/A'}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Price</span>
                  <span data-test-id={`item-price-${item.id}`} className="text-slate-700 font-semibold">${item.purchasePrice?.toFixed(2) || '0.00'}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Monthly</span>
                  <span data-test-id={`item-monthly-cost-${item.id}`} className="text-slate-700 font-semibold">
                    ${realMonthlyCost.toFixed(2)}/mo
                  </span>
                </div>
              </div>

              <div className="text-[9px] text-slate-300 font-medium pt-1">
                {new Date(item.purchaseDate).toLocaleDateString()}
              </div>
            </div>
            </div>
          )
        })}
      </div>

      {filteredItems.length === 0 && (
        <div data-test-id="empty-state" className="text-center py-20 bg-white rounded-3xl border-2 border-dashed border-slate-200">
          <p className="text-slate-400 font-medium text-lg">No items found. Start by taking a photo!</p>
        </div>
      )}
    </section>
  )
}

export default HomeItemList
