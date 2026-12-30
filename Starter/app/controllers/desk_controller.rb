class DeskController < ApplicationController
 def index
   @lots=scope.to_a
   @recent=Inspection.includes(:lot).order(id: :desc).limit(8)
 end
 def data
   render json:scope.map(&:snapshot)
 end
 def scope
   list=Lot.order(:code)
   list=list.where(code:params[:code]) if params[:code].present?
   list=list.where(state:params[:state]) if params[:state].present?
   list
 end
 
end
