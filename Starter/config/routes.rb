Rails.application.routes.draw do
  root 'desk#index'
  get 'data', to: 'desk#data'

end
