import React from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { useLiveQuery } from 'dexie-react-hooks';
import { db } from '../db';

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

  return (
    <div className="max-w-4xl mx-auto p-4 md:p-8 space-y-8">
      <div className="flex justify-between items-center">
        <Link to="/" className="text-blue-600 font-bold flex items-center gap-2 hover:underline">
          <span>←</span> Back to Collection
        </Link>
        <div className="flex gap-3">
          <Link 
            to={`/edit/${item.id}`}
            className="bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold py-2 px-6 rounded-xl transition-all"
          >
            Edit
          </Link>
          <button 
            onClick={handleDelete}
            className="bg-red-50 hover:bg-red-100 text-red-600 font-bold py-2 px-6 rounded-xl transition-all"
          >
            Delete
          </button>
        </div>
      </div>

      <div className="bg-white rounded-3xl shadow-xl border border-slate-100 overflow-hidden">
        <div className="grid md:grid-cols-2 gap-0">
          {/* Photo */}
          <div className="bg-slate-900 flex items-center justify-center p-2 min-h-[300px]">
            <img src={item.photo} alt={item.name} className="w-full h-auto max-h-[600px] object-contain shadow-2xl rounded-2xl" />
          </div>

          {/* Details */}
          <div className="p-8 space-y-6">
            <div>
              <h1 className="text-3xl font-black text-slate-900 tracking-tight leading-tight">{item.name}</h1>
              <div className="flex flex-wrap gap-2 mt-3">
                {item.tags.map(tag => (
                  <span key={tag} className="text-[10px] bg-blue-50 text-blue-600 px-3 py-1 rounded-full uppercase font-black tracking-widest">
                    {tag}
                  </span>
                ))}
              </div>
            </div>

            {item.description && (
              <div className="space-y-2">
                <h3 className="text-xs font-black text-slate-400 uppercase tracking-widest">Description</h3>
                <p className="text-slate-600 leading-relaxed font-medium">{item.description}</p>
              </div>
            )}

            <div className="grid grid-cols-2 gap-6 pt-4 border-t border-slate-50">
              <DetailField label="Color" value={item.color} />
              <DetailField label="Material" value={item.material} />
              <DetailField label="Weight" value={item.weight ? `${item.weight} kg` : 'N/A'} />
              <DetailField label="Estimated Price" value={`€${item.purchasePrice?.toFixed(2)}`} />
              <DetailField label="Created" value={new Date(item.creationTime).toLocaleDateString()} />
              <DetailField label="Purchase Date" value={new Date(item.purchaseDate).toLocaleDateString()} />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

const DetailField = ({ label, value }: { label: string, value: string }) => (
  <div className="space-y-1">
    <span className="text-[10px] font-black text-slate-400 uppercase tracking-widest">{label}</span>
    <p className="text-slate-800 font-bold truncate capitalize">{value || 'N/A'}</p>
  </div>
);

export default ItemDetail;
