import React from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { db } from '../db';
import { calculateRealMonthlyCost } from '../utils/itemCostUtils';
import ColorSwatch from './ColorSwatch';
import { normalizeItemColor } from '../itemColor';
import { getItemSizeDisplayName } from '../itemSize';

const ItemDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const item = useLiveQuery(() => db.items.get(id || ''));

  const handleDelete = async () => {
    if (confirm('Are you sure you want to delete this item?')) {
      await db.items.delete(id || '');
      navigate('/');
    }
  };

  if (item === undefined) return <div className="p-8 text-center text-slate-500 font-bold animate-pulse">Loading...</div>;
  if (item === null) return <div className="p-8 text-center text-red-500 font-bold">Item not found</div>;

  const realMonthlyCost = calculateRealMonthlyCost(item.purchasePrice || 0, item.purchaseDate);

  return (
    <div data-test-id="item-detail-page" className="max-w-4xl mx-auto p-4 md:p-8 space-y-8">
      <div className="flex justify-between items-center">
        <Link to="/" data-test-id="back-to-collection-link" className="text-blue-600 font-bold flex items-center gap-2 hover:underline">
          <span>←</span> Back to Collection
        </Link>
        <div className="flex gap-3">
          <Link 
            to={`/edit/${item.id}`}
            data-test-id="edit-item-link"
            className="bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold py-2 px-6 rounded-xl transition-all"
          >
            Edit
          </Link>
          <button 
            onClick={handleDelete}
            data-test-id="delete-item-button"
            className="bg-red-50 hover:bg-red-100 text-red-600 font-bold py-2 px-6 rounded-xl transition-all"
          >
            Delete
          </button>
        </div>
      </div>

      <div className="bg-white rounded-3xl shadow-xl border border-slate-100 overflow-hidden">
        <div className="grid md:grid-cols-2 gap-0">
          {/* Photo */}
          <div className="flex items-center justify-center p-6 min-h-[300px]">
            <div className="w-full max-w-[520px] aspect-square rounded-full overflow-hidden shadow-2xl">
              <img src={item.photo} alt={item.name} className="w-full h-full object-cover" />
            </div>
          </div>

          {/* Details */}
          <div className="p-8 space-y-6">
            <div>
              <h1 data-test-id="item-detail-name" className="text-3xl font-black text-slate-900 tracking-tight leading-tight">{item.name}</h1>
              {item.description && (
                <p data-test-id="item-detail-description" className="mt-2 text-slate-600 font-medium leading-relaxed">
                  {item.description}
                </p>
              )}
              <div data-test-id="item-detail-tags" className="flex flex-wrap gap-2 mt-3">
                {item.tags.map(tag => (
                  <span key={tag} className="text-[10px] bg-blue-50 text-blue-600 px-3 py-1 rounded-full uppercase font-black tracking-widest">
                    {tag}
                  </span>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-6 pt-4 border-t border-slate-50">
              <DetailField label="Size" value={getItemSizeDisplayName(item.size)} testId="item-detail-size" />
              <ColorDetailField label="Color" color={item.color} testId="item-detail-color" />
              <DetailField label="Material" value={item.material} testId="item-detail-material" />
              <DetailField label="Weight" value={item.weight ? `${item.weight} kg` : 'N/A'} testId="item-detail-weight" />
              <DetailField label="Estimated Price (USD)" value={`$${item.purchasePrice?.toFixed(2)}`} testId="item-detail-price" />
              <DetailField label="Real Monthly Cost" value={`$${realMonthlyCost.toFixed(2)}/mo`} testId="item-detail-monthly-cost" />
              <DetailField label="Created" value={new Date(item.creationTime).toLocaleDateString()} testId="item-detail-created" />
              <DetailField label="Purchase Date" value={new Date(item.purchaseDate).toLocaleDateString()} testId="item-detail-purchase-date" />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

const DetailField = ({ label, value, testId }: { label: string, value: string, testId: string }) => (
  <div className="space-y-1">
    <span className="text-[10px] font-black text-slate-400 uppercase tracking-widest">{label}</span>
    <p data-test-id={testId} className="text-slate-800 font-bold truncate capitalize">{value || 'N/A'}</p>
  </div>
);

const ColorDetailField = ({ label, color, testId }: { label: string, color: unknown, testId: string }) => (
  <div className="space-y-1">
    <span className="text-[10px] font-black text-slate-400 uppercase tracking-widest">{label}</span>
    <span data-test-id={testId} aria-label={normalizeItemColor(color)} className="inline-flex">
      <ColorSwatch color={color} />
    </span>
  </div>
)

export default ItemDetail;
